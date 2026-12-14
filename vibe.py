#!/usr/bin/env python3
"""
Vibe Motion — Clean 3-Command AI-Native 3D Video Pipeline

  python vibe.py analyze <project> [--input video.mp4]
  python vibe.py preview <project> [--times 1.2,2.1,3.5,...]
  python vibe.py render  <project> [--fps 60]

Architecture:
  1. ANALYZE : Whisper word clock + audio RMS accents + motion windows + cues_sheet.jpg + smoothed ONNX person matte
  2. DIRECT  : AI writes ONE bespoke, self-contained projects/<name>/film.js using vibe/vibe_kit.js
  3. PREVIEW : Live browser scrubbing (preview.html) + 5-second composited keyframe sheet
  4. RENDER  : Deterministic 60fps time-locked Chromium capture -> OpenCV/NumPy AR sandwich -> NVENC MP4 + 0ms SFX master
"""
from __future__ import annotations

import argparse
import base64
import concurrent.futures
import json
import math
import os
import shutil
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path
from typing import Any
from urllib.parse import quote

import cv2
import numpy as np
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from koubo.asr import transcribe_video
from koubo.audio import extract_mastered_voice, resolve_ffmpeg_binaries
from koubo.config import ASSETS_AUDIO_CUSTOM_DIR, ASSETS_AUDIO_V3_DIR
from koubo.ledger import sync_finished_videos_archive
from koubo.probe import probe_video
from koubo.segment import PersonSegmenter
from koubo.speech_sync import build_speech_skeleton
from koubo.tts import ARK_PRESET_VOICES, VOICE_STYLE_PRESETS, generate_project_voiceover

VIBE_DIR = ROOT / "vibe"
STAGE_HTML = VIBE_DIR / "stage.html"
SAMPLE_RATE = 48000
_AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".aac"}


def _is_audio_file(path: Path) -> bool:
    return path.suffix.lower() in _AUDIO_EXTS


def _probe_audio_duration(path: Path) -> float:
    """Probe duration (sec) for standalone audio or video files via ffprobe."""
    _, ffprobe_bin = resolve_ffmpeg_binaries()
    cmd = [
        ffprobe_bin, "-v", "quiet", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=True)
    data = json.loads(res.stdout)
    fmt = data.get("format") or {}
    if fmt.get("duration"):
        return float(fmt["duration"])
    for st in data.get("streams") or []:
        if st.get("duration"):
            return float(st["duration"])
    return 0.0


def _resolve_vibe_voice_source(proj: Path | None, inp: Path, meta: dict[str, Any] | None = None) -> Path | None:
    """Resolve standalone voiceover source (meta.voiceFile -> timeline.json -> voice_master.wav -> input.mp4)."""
    m = meta if isinstance(meta, dict) else {}
    voice_rel = str(m.get("voiceFile") or m.get("voice_file") or "").strip()
    if voice_rel:
        cand = Path(voice_rel)
        if not cand.is_absolute() and proj is not None:
            cand = (proj / voice_rel).resolve()
        if cand.is_file():
            return cand
    if proj is not None:
        tl_path = proj / "timeline.json"
        if tl_path.is_file():
            try:
                tl = json.loads(tl_path.read_text(encoding="utf-8"))
                tl_v = str(tl.get("voice_file") or "").strip()
                if tl_v:
                    cand = Path(tl_v)
                    if not cand.is_absolute():
                        cand = (proj / tl_v).resolve()
                    if cand.is_file():
                        return cand
            except Exception:
                pass
        vm = proj / "voice_master.wav"
        if vm.is_file():
            return vm
    if inp.is_file():
        return inp
    return None


def _resolve_vibe_duration(proj: Path, inp: Path, film_meta: dict[str, Any] | None = None) -> float:
    """Resolve project duration seamlessly for video+AR, standalone voiceover, and pure-BGM projects."""
    if inp.is_file():
        return float(probe_video(inp)["duration"])
    meta = (film_meta or {}).get("meta") if isinstance(film_meta, dict) else None
    if isinstance(meta, dict):
        if meta.get("duration") and float(meta["duration"]) > 0.1:
            return float(meta["duration"])
        for key in ("voiceFile", "voice_file", "bgmFile"):
            rel = str(meta.get(key) or "").strip()
            if rel:
                cand = Path(rel) if Path(rel).is_absolute() else (proj / rel).resolve()
                if cand.is_file():
                    d = _probe_audio_duration(cand)
                    if d > 0.1:
                        return d
    vm = proj / "voice_master.wav"
    if vm.is_file():
        d = _probe_audio_duration(vm)
        if d > 0.1:
            return d
    tl_path = proj / "timeline.json"
    if tl_path.is_file():
        try:
            tl = json.loads(tl_path.read_text(encoding="utf-8"))
            if tl.get("duration") and float(tl["duration"]) > 0.1:
                return float(tl["duration"])
            for key in ("voice_file", "bgm_file"):
                rel = str(tl.get(key) or "").strip()
                if rel and (proj / rel).is_file():
                    d = _probe_audio_duration(proj / rel)
                    if d > 0.1:
                        return d
        except Exception:
            pass
    for ext in (".wav", ".mp3", ".m4a", ".flac", ".ogg"):
        for cand in sorted(proj.glob(f"*{ext}")):
            if cand.is_file():
                d = _probe_audio_duration(cand)
                if d > 0.1:
                    return d
    raise FileNotFoundError(
        f"找不到 {inp}，且无法从 film.js (meta.duration / meta.voiceFile / meta.bgmFile)、voice_master.wav 或 timeline.json 确定时长。"
    )


def _build_vibe_stage_speech_bundle(proj: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Load compact word-level speech skeleton and subtitles for injection into vibe/stage.html."""
    sk_path = proj / "output" / "speech_skeleton.json"
    sub_path = proj / "subtitles.json"
    skeleton: dict[str, Any] | None = None
    if sk_path.is_file():
        try:
            loaded = json.loads(sk_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                skeleton = loaded
        except Exception:
            skeleton = None
    elif sub_path.is_file() or (proj / "transcript.json").is_file():
        try:
            skeleton = build_speech_skeleton(proj, write=False)
        except Exception:
            skeleton = None

    subtitles: list[dict[str, Any]] = []
    if sub_path.is_file():
        try:
            raw_subs = json.loads(sub_path.read_text(encoding="utf-8"))
            if isinstance(raw_subs, list):
                for s in raw_subs:
                    if isinstance(s, dict) and str(s.get("text") or "").strip():
                        subtitles.append({
                            "start": round(float(s.get("start", 0.0)), 3),
                            "end": round(float(s.get("end", 0.0)), 3),
                            "text": str(s.get("text") or "").strip(),
                        })
        except Exception:
            subtitles = []

    if not isinstance(skeleton, dict):
        return {}, subtitles

    compact_words: list[dict[str, Any]] = []
    compact_lines: list[dict[str, Any]] = []
    for ln in (skeleton.get("lines") or []):
        if not isinstance(ln, dict):
            continue
        compact_lines.append({
            "index": int(ln.get("index", len(compact_lines) + 1)),
            "start": round(float(ln.get("start", 0.0)), 3),
            "end": round(float(ln.get("end", 0.0)), 3),
            "text": str(ln.get("text") or "").strip(),
        })
        for w in (ln.get("words") or []):
            if not isinstance(w, dict):
                continue
            compact_words.append({
                "w": str(w.get("word", "")),
                "s": round(float(w.get("start", 0.0)), 3),
                "e": round(float(w.get("end", 0.0)), 3),
            })

    if not subtitles and compact_lines:
        subtitles = [
            {"start": ln["start"], "end": ln["end"], "text": ln["text"]}
            for ln in compact_lines
            if ln["text"]
        ]

    speech_payload = {
        "duration": round(float(skeleton.get("duration") or 0.0), 3),
        "word_timing_source": str(skeleton.get("word_timing_source") or ""),
        "words": compact_words,
        "lines": compact_lines,
        "pauses": skeleton.get("pauses") or [],
        "emphasis_peaks": [
            {
                "w": str(e.get("word", "")),
                "t": round(float(e.get("t", 0.0)), 3),
                "db": round(float(e.get("boost_db", 0.0)), 1),
            }
            for e in (skeleton.get("emphasis_peaks") or [])
            if isinstance(e, dict)
        ],
        "energy_hz": int(skeleton.get("energy_hz") or 20),
        "energy_curve": skeleton.get("energy_curve") or [],
    }
    return speech_payload, subtitles


def _write_speech_stage_data(proj: Path) -> Path | None:
    """Persist compact JS data file so live browser preview.html gets identical speech/subtitle hooks."""
    speech_payload, subtitles = _build_vibe_stage_speech_bundle(proj)
    if not speech_payload and not subtitles:
        return None
    out = proj / "output" / "speech_stage_data.js"
    out.parent.mkdir(parents=True, exist_ok=True)
    js_txt = (
        "window.__VIBE_SPEECH = " + json.dumps(speech_payload, ensure_ascii=False) + ";\n"
        "window.__VIBE_SUBTITLES = " + json.dumps(subtitles, ensure_ascii=False) + ";\n"
    )
    out.write_text(js_txt, encoding="utf-8")
    return out


def _ensure_project(proj_arg: str) -> Path:
    p = Path(proj_arg)
    if not p.is_absolute():
        p = (ROOT / proj_arg).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def _file_uri(path: Path) -> str:
    return path.resolve().as_uri()


def _gpu_chrome_args() -> list[str]:
    args = [
        "--allow-file-access-from-files",
        "--disable-web-security",
        "--enable-webgl",
        "--ignore-gpu-blocklist",
        "--enable-gpu-rasterization",
        "--enable-accelerated-2d-canvas",
        "--disable-gpu-sandbox",
        "--force_high_performance_gpu",
        "--autoplay-policy=no-user-gesture-required",
    ]
    if sys.platform == "win32":
        args.extend(["--use-gl=angle", "--use-angle=d3d11"])
    return args


# -----------------------------------------------------------------------------
# 1. ANALYZE: Audio Master Clock + Gesture Cues + Temporally-Smoothed Matte
# -----------------------------------------------------------------------------
class _AudioPeaksList(list):
    """Backwards-compatible list of audio peak dicts enriched with beat-grid attributes."""

    def __init__(self, items: list[dict[str, Any]], beat_grid: dict[str, Any] | None = None) -> None:
        super().__init__(items)
        grid = beat_grid or {"bpm": 120.0, "phase_s": 0.0, "beats": [], "downbeats": [], "sections": []}
        self.beat_grid = grid
        self.bpm = float(grid.get("bpm", 120.0))
        self.phase_s = float(grid.get("phase_s", 0.0))
        self.beats = list(grid.get("beats") or [])
        self.downbeats = list(grid.get("downbeats") or [])
        self.sections = list(grid.get("sections") or [])


def _audio_analyze_beat_grid(video_path: Path) -> dict[str, Any]:
    """Extract stereo audio and run unified non-vocal beat-grid analysis (bpm, beats, downbeats, sections)."""
    from koubo.audio import analyze_beat_grid

    try:
        return analyze_beat_grid(video_path, sr=SAMPLE_RATE)
    except Exception:
        return {"bpm": 120.0, "phase_s": 0.0, "beats": [], "downbeats": [], "sections": []}


def _compute_audio_peaks(video_path: Path, duration: float) -> list[dict[str, Any]]:
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    cmd = [
        ffmpeg_bin, "-v", "error", "-i", str(video_path),
        "-ac", "1", "-ar", "16000", "-f", "f32le", "pipe:1",
    ]
    raw = subprocess.check_output(cmd)
    samples = np.frombuffer(raw, dtype=np.float32)
    beat_grid = _audio_analyze_beat_grid(video_path)
    beats = list(beat_grid.get("beats") or [])
    downbeats_set = {round(b, 2) for b in (beat_grid.get("downbeats") or [])}
    bpm = float(beat_grid.get("bpm", 120.0))

    if samples.size < 1600:
        return _AudioPeaksList([], beat_grid)
    hop = 1600  # 0.10s windows
    n_win = samples.size // hop
    rms = np.sqrt(np.mean(samples[: n_win * hop].reshape(n_win, hop) ** 2, axis=1) + 1e-10)
    db = 20.0 * np.log10(rms + 1e-10)
    med = float(np.median(db))
    peaks: list[dict[str, Any]] = []
    for i in range(1, len(db) - 1):
        if db[i] > med + 6.0 and db[i] >= db[i - 1] and db[i] >= db[i + 1]:
            t = round(i * 0.10, 2)
            if not peaks or t - peaks[-1]["t"] >= 0.35:
                nearest_beat = min(beats, key=lambda b: abs(b - t)) if beats else None
                peaks.append({
                    "t": t,
                    "db": round(float(db[i]), 1),
                    "bpm": bpm,
                    "nearest_beat": round(float(nearest_beat), 3) if nearest_beat is not None else None,
                    "is_downbeat": bool(nearest_beat is not None and abs(nearest_beat - t) <= 0.12 and round(nearest_beat, 2) in downbeats_set),
                })
    return _AudioPeaksList(peaks, beat_grid)


def _build_matte_and_motion(
    video_path: Path,
    matte_out: Path,
    cues_sheet_out: Path,
    *,
    force: bool = False,
) -> dict[str, Any]:
    cap = cv2.VideoCapture(str(video_path))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    duration = total / fps if fps > 0 else 0.0

    need_matte = force or not matte_out.is_file()
    seg = PersonSegmenter() if need_matte else None

    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    matte_proc = None
    if need_matte:
        matte_out.parent.mkdir(parents=True, exist_ok=True)
        matte_proc = subprocess.Popen(
            [
                ffmpeg_bin, "-y", "-v", "error",
                "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{w}x{h}", "-r", f"{fps:.6f}",
                "-i", "pipe:0",
                "-c:v", "libx264", "-crf", "14", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                str(matte_out),
            ],
            stdin=subprocess.PIPE,
        )

    prev_small = None
    prev_alpha = None
    motion_scores: list[tuple[float, float]] = []
    sheet_frames: list[tuple[float, np.ndarray]] = []
    next_sheet_t = 0.0
    sheet_step = 0.5 if duration <= 25.0 else max(0.5, duration / 42.0)

    idx = 0
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        t = idx / fps
        small = cv2.resize(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), (160, 90))
        diff_val = 0.0
        if prev_small is not None:
            diff_val = float(np.mean(np.abs(small.astype(np.float32) - prev_small.astype(np.float32))))
        prev_small = small
        motion_scores.append((t, diff_val))

        if t + 1e-4 >= next_sheet_t:
            sheet_frames.append((t, bgr.copy()))
            next_sheet_t += sheet_step

        if need_matte and seg is not None and matte_proc is not None and matte_proc.stdin is not None:
            raw_a = seg.segment_person_alpha(bgr).astype(np.float32)
            if raw_a.ndim == 3:
                raw_a = raw_a[..., 0]
            if raw_a.max() > 1.0:
                raw_a /= 255.0
            # Motion-adaptive temporal EMA: rock-steady edges when still, crisp tracking when finger sweeps fast
            if prev_alpha is None:
                smooth_a = raw_a
            else:
                blend = 0.88 if diff_val > 3.5 else 0.62
                smooth_a = blend * raw_a + (1.0 - blend) * prev_alpha
            prev_alpha = smooth_a
            u8 = np.clip(smooth_a * 255.0, 0, 255).astype(np.uint8)
            matte_proc.stdin.write(u8.tobytes())
        idx += 1

    cap.release()
    if matte_proc is not None:
        if matte_proc.stdin:
            matte_proc.stdin.close()
        matte_proc.wait()

    # Build cues_sheet.jpg with subtle 0.1 normalized grid for exact AI spatial grounding
    cols = 6
    tw, th = 320, 180
    rows = max(1, math.ceil(len(sheet_frames) / cols))
    canvas = Image.new("RGB", (cols * tw, rows * th), (14, 16, 22))
    draw = ImageDraw.Draw(canvas)
    for i, (t_val, bgr) in enumerate(sheet_frames):
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        im = Image.fromarray(rgb).resize((tw, th), Image.Resampling.LANCZOS)
        r, c = divmod(i, cols)
        x0, y0 = c * tw, r * th
        canvas.paste(im, (x0, y0))
        # Subtle 0.25 spatial guide lines
        for frac in (0.25, 0.5, 0.75):
            gx = int(x0 + tw * frac)
            gy = int(y0 + th * frac)
            draw.line([(gx, y0), (gx, y0 + th)], fill=(255, 225, 80, 60), width=1)
            draw.line([(x0, gy), (x0 + tw, gy)], fill=(255, 225, 80, 60), width=1)
        draw.rectangle([x0 + 4, y0 + 4, x0 + 82, y0 + 23], fill=(0, 0, 0))
        draw.text((x0 + 8, y0 + 7), f"{t_val:05.2f}s", fill=(255, 232, 96))
    canvas.save(cues_sheet_out, quality=88)

    # Detect gesture/motion burst windows
    vals = np.array([m[1] for m in motion_scores], dtype=np.float32) if motion_scores else np.zeros(1)
    thr = float(np.median(vals) + max(1.8, np.std(vals) * 0.9))
    windows: list[dict[str, float]] = []
    in_win = False
    w_start = 0.0
    w_peak = 0.0
    for t_val, mv in motion_scores:
        if mv >= thr:
            if not in_win:
                in_win = True
                w_start = t_val
                w_peak = mv
            else:
                w_peak = max(w_peak, mv)
        elif in_win:
            if t_val - w_start >= 0.22:
                windows.append({"start": round(w_start, 2), "end": round(t_val, 2), "peak": round(w_peak, 2)})
            in_win = False
    if in_win:
        windows.append({"start": round(w_start, 2), "end": round(duration, 2), "peak": round(w_peak, 2)})

    return {
        "fps": round(fps, 3),
        "width": w,
        "height": h,
        "frames": idx,
        "duration": round(duration, 3),
        "motion_windows": windows,
    }


def _safe_rel_or_uri(target: Path, base: Path) -> str:
    try:
        return os.path.relpath(target, base).replace("\\", "/")
    except ValueError:
        return _file_uri(target)


def _camera_track_script(proj: Path) -> str:
    path = proj / "cache" / "camera_track.json"
    if not path.is_file():
        return ""
    data = json.loads(path.read_text(encoding="utf-8"))
    return "window.__VIBE_CAMERA_TRACK = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n"


def _write_preview_launcher(proj: Path, *, width: int | None = None, height: int | None = None,
                            media: Path | None = None) -> Path:
    rel_stage = _safe_rel_or_uri(STAGE_HTML, proj)
    film_rel = _safe_rel_or_uri(proj / "film.js", VIBE_DIR)
    video_rel = _safe_rel_or_uri(media or proj / "input.mp4", VIBE_DIR)
    dim_q = f"&w={int(width)}&h={int(height)}" if (width and height) else ""
    sp_file = proj / "output" / "speech_stage_data.js"
    sp_q = f"&speechData={quote(_safe_rel_or_uri(sp_file, VIBE_DIR))}" if sp_file.is_file() else ""
    target = f"{rel_stage}?mode=preview&film={quote(film_rel)}&video={quote(video_rel)}{dim_q}{sp_q}"
    track_file = proj / "cache" / "camera_track_data.js"
    track_script = _camera_track_script(proj)
    if track_script:
        track_file.write_text(track_script, encoding="utf-8")
    if track_file.is_file():
        target += f"&trackData={quote(_safe_rel_or_uri(track_file, VIBE_DIR))}"
    html = f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>Vibe Motion Preview - {proj.name}</title>
<meta http-equiv="refresh" content="0; url={target}">
</head><body style="background:#070a12;color:#fff;font-family:sans-serif;padding:40px;">
<a style="color:#818cf8" href="{target}">Open Vibe Motion Live Preview</a>
</body></html>
"""
    out = proj / "preview.html"
    out.write_text(html, encoding="utf-8")
    return out


def _analyze_voiceover_project(proj: Path, voice_src: Path) -> dict[str, Any]:
    """Analyze standalone voiceover audio (no video required): ASR if needed + word-level speech skeleton + vocal peaks."""
    t0 = time.perf_counter()
    dur = _probe_audio_duration(voice_src)
    if not (proj / "subtitles.json").is_file() and not (proj / "transcript.json").is_file():
        print(f"[analyze] Transcribing standalone voiceover: {voice_src.name} ({dur:.2f}s) ...")
        transcribe_video(voice_src, proj)
    skeleton = build_speech_skeleton(proj, write=True)
    peaks = _compute_audio_peaks(voice_src, dur)
    segments = [
        {"start": ln["start"], "end": ln["end"], "text": ln["text"], "words": ln.get("words") or []}
        for ln in (skeleton.get("lines") or [])
    ]
    timeline = {
        "project": proj.name,
        "audio_mode": "voice",
        "voice_file": voice_src.name,
        "subtitles_file": "subtitles.json" if (proj / "subtitles.json").is_file() else "",
        "speech_skeleton": "output/speech_skeleton.json",
        "has_video": False,
        "input": str(voice_src),
        "width": 1920,
        "height": 1080,
        "fps": 60.0,
        "duration": round(max(dur, float(skeleton.get("duration") or 0.0)), 3),
        "word_timing_source": skeleton.get("word_timing_source", ""),
        "audio_peaks": list(peaks),
        "emphasis_peaks": skeleton.get("emphasis_peaks") or [],
        "pauses": skeleton.get("pauses") or [],
        "motion_windows": [],
        "segments": segments,
    }
    tl_path = proj / "timeline.json"
    tl_path.write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_speech_stage_data(proj)
    preview_launcher = _write_preview_launcher(proj, media=voice_src)
    dt = time.perf_counter() - t0
    sm = skeleton.get("summary") or {}
    print(f"[analyze] Standalone voiceover analysis done in {dt:.1f}s!")
    print(f"  timeline : {tl_path}")
    print(f"  voice    : {voice_src.name} ({timeline['duration']:.2f}s | {sm.get('line_count', 0)} lines | {sm.get('word_count', 0)} words | {sm.get('emphasis_peak_count', 0)} emphasis peaks)")
    print(f"  skeleton : {skeleton.get('skeleton_path')}")
    print(f"  preview  : {preview_launcher}")
    for seg in segments:
        print(f"    [{seg['start']:05.2f}-{seg['end']:05.2f}s] {seg['text']}")
    return timeline


def cmd_voice(args: argparse.Namespace) -> None:
    """Generate Doubao Seed Audio 1.5 voiceover + word-level speech skeleton directly for Vibe 60fps 3D films."""
    proj = _ensure_project(args.project)
    print(f"[voice] Generating Doubao Seed Audio 1.5 voiceover for {proj.name} (voice={args.voice}, style={args.style}) ...")
    res = generate_project_voiceover(
        proj,
        text=args.text,
        script_path=args.script,
        voice=args.voice,
        style=args.style,
        custom_prompt=args.prompt,
        speech_rate=args.rate,
        loudness_rate=args.loudness,
        pitch_rate=args.pitch,
        max_sub_chars=args.max_chars,
        aspect=args.aspect,
        no_presenter=True,
        create_blank_video=False,
        sync_storyboard=False,
        backup_existing=not args.no_backup,
    )
    voice_wav = Path(res["wav_path"])
    print(
        f"[voice] Generated clean narration: {voice_wav.name} ({res['video_duration_sec']:.2f}s, "
        f"lead trim {res['lead_trim_sec']:.2f}s, {res['subtitles_count']} subtitles)"
    )
    _analyze_voiceover_project(proj, voice_wav)


def _parse_occluder_box(value: str):
    try:
        box = tuple(map(float, value.split(",")))
        x, y, w, h = box
        if 0 <= x < x + w <= 1 and 0 <= y < y + h <= 1:
            return box
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("请用 x,y,w,h 框选画面内物体，坐标和宽高均按 0 到 1 归一化")


def cmd_track(args: argparse.Namespace) -> None:
    from koubo.camera_track import track_video_camera

    proj = _ensure_project(args.project)
    inp = proj / "input.mp4"
    src = Path(args.input).resolve() if args.input else inp
    if not src.is_file():
        raise FileNotFoundError(f"找不到实拍视频 {src}")
    if src != inp.resolve():
        shutil.copy2(src, inp)
    data = track_video_camera(inp, proj, solver=args.solver, max_frames=args.max_frames,
                              max_image_size=args.max_size, fov_deg=args.fov, plane_span_m=args.plane_span,
                              occluder_box=args.occluder_box, occluder_frame=args.occluder_frame)
    intr = data["intrinsics"]
    _write_preview_launcher(proj, width=intr["width"], height=intr["height"])
    q = data["quality"]
    print(f"[track] {data['solver']}  重投影误差 {q['reprojection_error_px']:.3f} px  "
          f"三维点 {q['num_points_3d']}  注册 {q['registered_frames']}/{q['sampled_frames']} "
          f"({q['registration_ratio']:.1%})")
    print(f"平面数 {1 + len(data['planes']['surfaces'])}  主光方向 "
          f"{[round(v, 3) for v in data['lighting']['sun_dir']]}")
    print(f"诊断图 {proj / 'output' / 'track_diagnostics.jpg'}")
    if not q["passed"]:
        print("追踪质量未达标，请检查诊断图和原片视差。")


def cmd_analyze(args: argparse.Namespace) -> None:
    proj = _ensure_project(args.project)
    inp = proj / "input.mp4"
    audio_src: Path | None = None
    voice_arg = getattr(args, "voice", None)
    if voice_arg:
        vsrc = Path(voice_arg).resolve()
        if not vsrc.is_file():
            raise FileNotFoundError(f"Voiceover audio not found: {vsrc}")
        dst_voice = proj / "voice_master.wav" if vsrc.suffix.lower() == ".wav" else proj / vsrc.name
        if vsrc != dst_voice.resolve():
            shutil.copy2(vsrc, dst_voice)
        _analyze_voiceover_project(proj, dst_voice)
        return

    if args.input:
        src = Path(args.input).resolve()
        if not src.is_file():
            raise FileNotFoundError(f"Input media not found: {src}")
        if _is_audio_file(src):
            dst_audio = proj / src.name
            if src != dst_audio.resolve():
                shutil.copy2(src, dst_audio)
            audio_src = dst_audio
        else:
            if src != inp.resolve():
                shutil.copy2(src, inp)

    if audio_src is None and not inp.is_file():
        vm = proj / "voice_master.wav"
        if vm.is_file():
            _analyze_voiceover_project(proj, vm)
            return
        for ext in (".wav", ".mp3", ".m4a", ".flac", ".ogg"):
            found = sorted(proj.glob(f"*{ext}"))
            if found:
                audio_src = found[0]
                break

    if audio_src is not None and not inp.is_file():
        t0 = time.perf_counter()
        dur = _probe_audio_duration(audio_src)
        print(f"[analyze] Pure-BGM beat-grid analysis (no video required): {audio_src.name} ({dur:.2f}s) ...")
        peaks = _compute_audio_peaks(audio_src, dur)
        timeline = {
            "project": proj.name,
            "audio_mode": "bgm_direct",
            "bgm_file": audio_src.name,
            "input": str(audio_src),
            "width": 1920,
            "height": 1080,
            "fps": 60.0,
            "duration": round(dur, 3),
            "bpm": getattr(peaks, "bpm", 120.0),
            "phase_s": getattr(peaks, "phase_s", 0.0),
            "beats": getattr(peaks, "beats", []),
            "downbeats": getattr(peaks, "downbeats", []),
            "bgm_sections": getattr(peaks, "sections", []),
            "audio_peaks": list(peaks),
            "motion_windows": [],
            "segments": [],
        }
        tl_path = proj / "timeline.json"
        tl_path.write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
        preview_launcher = _write_preview_launcher(proj, media=audio_src)
        dt = time.perf_counter() - t0
        print(f"[analyze] Pure-BGM analysis done in {dt:.1f}s!")
        print(f"  timeline : {tl_path}")
        print(f"  bgm      : {audio_src.name} ({dur:.2f}s | {timeline['bpm']:.1f} BPM | {len(timeline['beats'])} beats | {len(timeline['downbeats'])} downbeats)")
        print(f"  preview  : {preview_launcher}")
        return

    if not inp.is_file():
        raise FileNotFoundError(f"No input.mp4 or BGM audio in {proj}; pass --input <video.mp4|bgm.mp3|bgm.wav>")

    t0 = time.perf_counter()
    print(f"[analyze] Probing & transcribing {inp} ...")
    probe = probe_video(inp)
    asr_dir = proj / "cache" / "asr"
    asr_dir.mkdir(parents=True, exist_ok=True)
    transcribe_video(inp, asr_dir)
    transcript = json.loads((asr_dir / "transcript.json").read_text(encoding="utf-8"))

    print("[analyze] Extracting audio accents, motion cues & smoothed ONNX person matte ...")
    peaks = _compute_audio_peaks(inp, float(probe["duration"]))
    matte_path = proj / "cache" / "matte.mp4"
    cues_sheet = proj / "cues_sheet.jpg"
    vis = _build_matte_and_motion(inp, matte_path, cues_sheet, force=args.force)

    timeline = {
        "project": proj.name,
        "input": str(inp),
        "width": vis["width"],
        "height": vis["height"],
        "fps": vis["fps"],
        "duration": vis["duration"],
        "matte": str(matte_path),
        "cues_sheet": str(cues_sheet),
        "audio_peaks": peaks,
        "motion_windows": vis["motion_windows"],
        "segments": transcript.get("segments", []),
    }
    tl_path = proj / "timeline.json"
    tl_path.write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    preview_launcher = _write_preview_launcher(proj)

    dt = time.perf_counter() - t0
    print(f"[analyze] Done in {dt:.1f}s!")
    print(f"  timeline : {tl_path}")
    print(f"  cues     : {cues_sheet}")
    print(f"  matte    : {matte_path}")
    print(f"  preview  : {preview_launcher}")
    print(f"  motion   : {len(vis['motion_windows'])} gesture windows | {len(peaks)} vocal peaks")
    for seg in timeline["segments"]:
        print(f"    [{seg['start']:05.2f}-{seg['end']:05.2f}s] {seg['text']}")


# -----------------------------------------------------------------------------
# 2. COMPOSITING ENGINE (Shared by preview & render — pixel-identical!)
# -----------------------------------------------------------------------------
def _apply_camera_and_resize(
    img: np.ndarray, out_w: int, out_h: int, scale: float, tx: float, ty: float
) -> np.ndarray:
    h, w = img.shape[:2]
    base_scale = max(out_w / float(w), out_h / float(h))
    s = base_scale * max(1.0, float(scale))
    M = np.array(
        [
            [s, 0.0, (out_w - w * s) * 0.5 + float(tx)],
            [0.0, s, (out_h - h * s) * 0.5 + float(ty)],
        ],
        dtype=np.float32,
    )
    return cv2.warpAffine(
        img, M, (out_w, out_h), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE
    )


def _build_vignette_mask(w: int, h: int) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx / w - 0.5) * 2.0
    ny = (yy / h - 0.5) * 2.0
    r2 = nx * nx * 0.85 + ny * ny * 1.1
    # Center stays bright; periphery softly deepens for studio depth separation
    return np.clip(1.0 - 0.52 * np.clip(r2, 0.0, 1.5), 0.32, 1.0)[..., None]


_VIBE_ALPHA_F32_LUT = np.arange(256, dtype=np.float32) / 255.0
_VIBE_INV_ALPHA_F32_LUT = 1.0 - _VIBE_ALPHA_F32_LUT


def _over_bgra(dst_bgr: np.ndarray, src_bgra: np.ndarray) -> np.ndarray:
    a_ch = src_bgra[:, :, 3]
    nz = cv2.findNonZero(a_ch)
    if nz is None:
        return dst_bgr
    rx, ry, rw, rh = cv2.boundingRect(nz)
    if rw <= 0 or rh <= 0:
        return dst_bgr
    a_roi = np.ascontiguousarray(a_ch[ry : ry + rh, rx : rx + rw])
    fg_roi = np.ascontiguousarray(src_bgra[ry : ry + rh, rx : rx + rw, :3])
    bg_roi = np.ascontiguousarray(dst_bgr[ry : ry + rh, rx : rx + rw])
    w1 = cv2.LUT(a_roi, _VIBE_ALPHA_F32_LUT)
    w2 = cv2.LUT(a_roi, _VIBE_INV_ALPHA_F32_LUT)
    out = dst_bgr.copy()
    out[ry : ry + rh, rx : rx + rw] = cv2.blendLinear(fg_roi, bg_roi, w1, w2)
    return out


def _decode_png_bgra(png_bytes: bytes) -> np.ndarray:
    arr = cv2.imdecode(np.frombuffer(png_bytes, np.uint8), cv2.IMREAD_UNCHANGED)
    if arr is None:
        raise RuntimeError("Failed to decode Chromium screenshot PNG")
    if arr.shape[2] == 3:
        arr = cv2.cvtColor(arr, cv2.COLOR_BGR2BGRA)
    return arr


def _capture_full_bgr(cdp) -> np.ndarray:
    res = cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 96, "optimizeForSpeed": True})
    raw = base64.b64decode(res["data"])
    arr = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    if arr is None:
        raise RuntimeError("Failed to decode CDP JPEG screenshot")
    return arr


def _capture_alpha_bgra(cdp) -> np.ndarray:
    res = cdp.send("Page.captureScreenshot", {"format": "png", "optimizeForSpeed": True})
    return _decode_png_bgra(base64.b64decode(res["data"]))


def _build_subtitle_cache(
    page,
    subtitles: list[dict[str, Any]],
    out_w: int,
    out_h: int,
    *,
    subtitle_style: Any = None,
) -> list[dict[str, Any]]:
    """Pre-render each unique browser-styled subtitle pill ONCE (bottom strip)."""
    if subtitle_style is not None:
        page.evaluate("(st) => window.__vibeApplySubtitleStyle && window.__vibeApplySubtitleStyle(st)", subtitle_style)
    strip_h = min(220, out_h)
    y0 = out_h - strip_h
    cache: list[dict[str, Any]] = []
    img_by_text: dict[str, np.ndarray] = {}
    for s in subtitles or []:
        txt = str(s.get("text") or "").strip()
        if not txt:
            continue
        if txt not in img_by_text:
            page.evaluate("(txt) => window.__vibeRenderSubOnly(txt)", txt)
            raw = page.screenshot(
                type="png",
                omit_background=True,
                clip={"x": 0, "y": y0, "width": out_w, "height": strip_h},
            )
            img_by_text[txt] = _decode_png_bgra(raw)
        cache.append({
            "start": float(s["start"]),
            "end": float(s["end"]),
            "strip": img_by_text[txt],
            "y0": y0,
        })
    page.evaluate("() => window.__vibeRestoreLayers()")
    return cache


def _overlay_cached_subtitle(comp_bgr: np.ndarray, t: float, sub_cache: list[dict[str, Any]]) -> np.ndarray:
    for item in sub_cache:
        s0, s1 = item["start"], item["end"]
        if s0 <= t <= s1:
            in_p = min(1.0, max(0.0, (t - s0) / 0.14))
            in_p = in_p * in_p * (3.0 - 2.0 * in_p)
            out_p = min(1.0, max(0.0, (s1 - t) / 0.12))
            out_p = out_p * out_p * (3.0 - 2.0 * out_p)
            op = min(in_p, out_p)
            if op <= 0.005:
                return comp_bgr
            strip = item["strip"]
            y0 = item["y0"]
            sh = strip.shape[0]
            dy = int(round((1.0 - in_p) * 10.0))
            dst_y0 = min(comp_bgr.shape[0], y0 + dy)
            src_h = min(sh, comp_bgr.shape[0] - dst_y0)
            if src_h <= 0:
                return comp_bgr
            sub_roi = strip[:src_h]
            a = (sub_roi[..., 3:4].astype(np.float32) * (op / 255.0))
            dst_roi = comp_bgr[dst_y0 : dst_y0 + src_h].astype(np.float32)
            blended = sub_roi[..., :3].astype(np.float32) * a + dst_roi * (1.0 - a)
            comp_bgr[dst_y0 : dst_y0 + src_h] = np.clip(blended, 0, 255).astype(np.uint8)
            return comp_bgr
    return comp_bgr


def _compose_ar_frame(
    presenter_bgr: np.ndarray | None,
    matte_gray: np.ndarray | None,
    *,
    out_w: int,
    out_h: int,
    plan: dict[str, Any],
    vignette: np.ndarray,
    back_bgra: np.ndarray | None,
    front_bgra: np.ndarray | None,
    full_bgr: np.ndarray | None,
    t: float = 0.0,
    sub_cache: list[dict[str, Any]] | None = None,
) -> np.ndarray:
    pass_mode = plan.get("passMode", "sandwich")
    if (pass_mode == "full" or presenter_bgr is None) and full_bgr is not None:
        comp = full_bgr.copy()
        if sub_cache:
            comp = _overlay_cached_subtitle(comp, t, sub_cache)
        return comp
    if presenter_bgr is None:
        presenter_bgr = np.zeros((out_h, out_w, 3), dtype=np.uint8)

    cam = plan.get("camera") or {}
    scale = float(cam.get("scale", 1.0))
    tx = float(cam.get("tx", 0.0))
    ty = float(cam.get("ty", 0.0))
    bg_dim = float(plan.get("bgDim", 0.0))

    pres = _apply_camera_and_resize(presenter_bgr, out_w, out_h, scale, tx, ty)
    if pass_mode in ("none", "ar_tracked"):
        if pass_mode == "ar_tracked" and front_bgra is not None:
            pres = _over_bgra(pres, front_bgra)
        if sub_cache:
            pres = _overlay_cached_subtitle(pres, t, sub_cache)
        return pres

    # Subtle cinematic background separation ONLY behind the presenter when 3D AR is active
    bg = pres
    if bg_dim > 0.005:
        dim_factor = 1.0 - bg_dim * 0.44
        vig_scale = np.clip(dim_factor * (1.0 - bg_dim * 0.35 + bg_dim * 0.35 * vignette[:, :, 0]), 0.0, 1.0)
        vig_u8 = cv2.cvtColor(np.clip(np.round(vig_scale * 255.0), 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
        bg = cv2.multiply(pres, vig_u8, scale=1.0 / 255.0, dtype=cv2.CV_8U)

    if pass_mode == "front_only" or matte_gray is None:
        comp = bg
        if pass_mode == "ar_occluded" and back_bgra is not None:
            comp = _over_bgra(comp, back_bgra)
        if front_bgra is not None:
            comp = _over_bgra(comp, front_bgra)
        if sub_cache:
            comp = _overlay_cached_subtitle(comp, t, sub_cache)
        return comp

    # True AR Depth Sandwich (supports both "sandwich" and single-pass "back_only"):
    # [Graded Presenter BG] -> [3D Back] -> [Crisp Presenter FG] -> [Optional 3D Front] -> [Cached Subtitles]
    comp = bg
    if back_bgra is not None:
        comp = _over_bgra(comp, back_bgra)

    matte_rs = _apply_camera_and_resize(matte_gray, out_w, out_h, scale, tx, ty)
    w1_fg = cv2.LUT(matte_rs, _VIBE_ALPHA_F32_LUT)
    w2_bg = cv2.LUT(matte_rs, _VIBE_INV_ALPHA_F32_LUT)
    comp = cv2.blendLinear(np.ascontiguousarray(pres), np.ascontiguousarray(comp), w1_fg, w2_bg)

    if front_bgra is not None:
        comp = _over_bgra(comp, front_bgra)
    if sub_cache:
        comp = _overlay_cached_subtitle(comp, t, sub_cache)
    return comp


def _prepare_vibe_video_frames(proj: Path, film_path: Path, *, fps: int = 30, max_w: int = 960) -> dict[str, dict[str, Any]]:
    """Pre-extract deterministic JPEG frames for video clips referenced inside film.js via Contract X4 framecache."""
    import re
    from koubo.framecache import extract_video_frames, frame_uri_pattern

    try:
        src_text = film_path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return {}
    refs = set(re.findall(r"""['"]([^'"]+\.(?:mp4|mov|mkv|webm|m4v))['"]""", src_text, flags=re.I))
    mapping: dict[str, dict[str, Any]] = {}
    for raw_ref in sorted(refs):
        cand = Path(raw_ref)
        if not cand.is_absolute():
            cand = (proj / raw_ref).resolve()
        if not cand.is_file():
            continue
        try:
            info = extract_video_frames(cand, fps=fps, max_w=max_w, cache_root=proj / "cache" / "stage_video")
            entry = {
                "uri_pattern": frame_uri_pattern(info),
                "fps": int(info["fps"]),
                "count": int(info["count"]),
                "w": int(info["w"]),
                "h": int(info["h"]),
            }
            norm = raw_ref.replace("\\", "/").lstrip("./")
            mapping[raw_ref] = entry
            mapping[norm] = entry
        except Exception:
            continue
    return mapping


def _open_stage_page(pw, proj: Path, out_w: int, out_h: int, *, external_sub: bool = True, fps: int = 30):
    film_path = proj / "film.js"
    if not film_path.is_file():
        raise FileNotFoundError(f"Missing film script: {film_path}")
    video_frames_map = _prepare_vibe_video_frames(proj, film_path, fps=fps)
    speech_payload, subs_payload = _build_vibe_stage_speech_bundle(proj)
    track_script = _camera_track_script(proj)
    try:
        browser = pw.chromium.launch(channel="chrome", headless=True, args=_gpu_chrome_args())
    except Exception:
        browser = pw.chromium.launch(headless=True, args=_gpu_chrome_args())
    context = browser.new_context(viewport={"width": out_w, "height": out_h}, device_scale_factor=1)
    init_js = (
        f"window.__VIBE_VIEWPORT = {{ w: {int(out_w)}, h: {int(out_h)} }};"
        f"window.__VIBE_VIDEO_FRAMES = {json.dumps(video_frames_map, ensure_ascii=False)};"
        f"window.__VIBE_SPEECH = {json.dumps(speech_payload, ensure_ascii=False)};"
        f"window.__VIBE_SUBTITLES = {json.dumps(subs_payload, ensure_ascii=False)};"
    )
    context.add_init_script(init_js + track_script)
    page = context.new_page()
    cdp = context.new_cdp_session(page)
    cdp.send("Emulation.setDefaultBackgroundColorOverride", {"color": {"r": 0, "g": 0, "b": 0, "a": 0}})
    errors: list[str] = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)

    film_rel = _safe_rel_or_uri(film_path, VIBE_DIR)
    sub_flag = "&nosub=1" if external_sub else ""
    if film_rel.startswith("file:"):
        film_dir_uri = _file_uri(film_path.parent)
        if not film_dir_uri.endswith("/"):
            film_dir_uri += "/"
        url = f"{_file_uri(STAGE_HTML)}?mode=render&filmDir={quote(film_dir_uri)}{sub_flag}&w={int(out_w)}&h={int(out_h)}"
        page.goto(url, wait_until="load")
        page.add_script_tag(path=str(film_path.resolve()))
    else:
        url = f"{_file_uri(STAGE_HTML)}?mode=render&film={quote(film_rel)}{sub_flag}&w={int(out_w)}&h={int(out_h)}"
        page.goto(url, wait_until="load")
    page.wait_for_function("() => window.__vibeReady === true", timeout=15000)
    if errors:
        print("[stage warnings/errors]:", errors[:5])
    meta = page.evaluate("() => window.__vibeMeta()")
    return browser, page, cdp, meta


def _capture_passes(page, cdp, t: float, pm: str):
    back_bgra = front_bgra = full_bgr = None
    if pm == "full":
        page.evaluate("(t) => window.__vibeRender(t, 'all')", float(t))
        full_bgr = _capture_full_bgr(cdp)
    elif pm == "ar_tracked":
        page.evaluate("(t) => window.__vibeRender(t, 'all')", float(t))
        front_bgra = _capture_alpha_bgra(cdp)
    elif pm == "front_only":
        page.evaluate("(t) => window.__vibeRender(t, 'front')", float(t))
        front_bgra = _capture_alpha_bgra(cdp)
    elif pm == "back_only":
        page.evaluate("(t) => window.__vibeRender(t, 'back')", float(t))
        back_bgra = _capture_alpha_bgra(cdp)
    elif pm in ("sandwich", "ar_occluded"):
        page.evaluate("(t) => window.__vibeRender(t, 'back')", float(t))
        back_bgra = _capture_alpha_bgra(cdp)
        page.evaluate("(t) => window.__vibeRender(t, 'front')", float(t))
        front_bgra = _capture_alpha_bgra(cdp)
    return back_bgra, front_bgra, full_bgr


class _MatteReader:
    """Decode only the requested mask, retaining each stream's own frame cursor."""

    def __init__(self, matte_path: Path):
        self.person = matte_path
        self.object = matte_path.with_name("occluder_matte.mp4")
        self.captures = {}
        self.last = {}

    def read(self, index: int, mode: str):
        if mode not in ("ar_occluded", "sandwich", "back_only"):
            return None
        paths = (self.object, self.person) if mode == "ar_occluded" else (self.person, self.object)
        for path in paths:
            if path not in self.captures:
                self.captures[path] = cv2.VideoCapture(str(path)) if path.is_file() else None
            cap = self.captures[path]
            if cap is None:
                continue
            previous, gray = self.last.get(path, (-1, None))
            if index == previous:
                return gray
            if index != previous + 1:
                cap.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, frame = cap.read()
            if ok:
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                self.last[path] = index, gray
                return gray
            self.last.pop(path, None)
        return None

    def release(self):
        for cap in self.captures.values():
            if cap is not None:
                cap.release()


# -----------------------------------------------------------------------------
# 3. PREVIEW: 5-Second Composited Keyframe Verification Sheet
# -----------------------------------------------------------------------------
def cmd_preview(args: argparse.Namespace) -> None:
    proj = _ensure_project(args.project)
    inp = proj / "input.mp4"
    matte_path = proj / "cache" / "matte.mp4"
    out_w, out_h = args.width, args.height

    has_video = inp.is_file()
    cap = cv2.VideoCapture(str(inp)) if has_video else None
    src_fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0) if cap is not None else 60.0
    mattes = _MatteReader(matte_path)

    stills_dir = proj / "output" / "stills"
    stills_dir.mkdir(parents=True, exist_ok=True)
    vignette = _build_vignette_mask(out_w, out_h)

    t0 = time.perf_counter()
    thumbs: list[tuple[float, np.ndarray]] = []
    with sync_playwright() as pw:
        browser, page, cdp, meta = _open_stage_page(pw, proj, out_w, out_h, external_sub=True)
        try:
            duration = _resolve_vibe_duration(proj, inp, meta)
            if args.times:
                times = [float(x.strip()) for x in args.times.split(",") if x.strip()]
            else:
                times = [round(duration * (i + 0.5) / 12.0, 2) for i in range(12)]
            sub_cache = _build_subtitle_cache(
                page,
                meta.get("subtitles") or [],
                out_w,
                out_h,
                subtitle_style=(meta.get("meta") or {}).get("subtitleStyle"),
            )
            # Playwright page.screenshot(omit_background=True) resets CDP background override to opaque white!
            cdp.send("Emulation.setDefaultBackgroundColorOverride", {"color": {"r": 0, "g": 0, "b": 0, "a": 0}})
            for t in times:
                pres_bgr = None
                matte_gray = None
                if cap is not None:
                    f_idx = max(0, int(round(t * src_fps)))
                    cap.set(cv2.CAP_PROP_POS_FRAMES, f_idx)
                    ok, pres_bgr = cap.read()
                    if not ok:
                        pres_bgr = None

                plan = page.evaluate("(t) => window.__vibeFramePlan(t)", float(t))
                pm = plan.get("passMode", "full" if pres_bgr is None else "sandwich")
                if pres_bgr is None:
                    pm = "full"
                else:
                    matte_gray = mattes.read(f_idx, pm)
                back_bgra, front_bgra, full_bgr = _capture_passes(page, cdp, float(t), pm)

                comp = _compose_ar_frame(
                    pres_bgr, matte_gray, out_w=out_w, out_h=out_h,
                    plan=plan, vignette=vignette,
                    back_bgra=back_bgra, front_bgra=front_bgra, full_bgr=full_bgr,
                    t=float(t), sub_cache=sub_cache,
                )
                still_p = stills_dir / f"still_{t:05.2f}s.png"
                cv2.imwrite(str(still_p), comp)
                thumbs.append((t, comp))
        finally:
            browser.close()

    if cap is not None:
        cap.release()
    mattes.release()

    cols = 4
    if out_h > out_w:
        tw, th = 270, 480
    else:
        tw = 480
        th = max(180, int(round(480 * out_h / max(1, out_w))))
    rows = max(1, math.ceil(len(thumbs) / cols))
    canvas = Image.new("RGB", (cols * tw, rows * th), (12, 14, 20))
    draw = ImageDraw.Draw(canvas)
    for i, (t_val, bgr) in enumerate(thumbs):
        im = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)).resize((tw, th), Image.Resampling.LANCZOS)
        r, c = divmod(i, cols)
        x0, y0 = c * tw, r * th
        canvas.paste(im, (x0, y0))
        draw.rectangle([x0 + 6, y0 + 6, x0 + 96, y0 + 28], fill=(0, 0, 0))
        draw.text((x0 + 11, y0 + 10), f"{t_val:05.2f}s", fill=(120, 240, 180))
    sheet_p = proj / "output" / "preview_sheet.jpg"
    _write_speech_stage_data(proj)
    preview_mix_rel = ""
    film_meta_dict = meta.get("meta") or {}
    voice_src = _resolve_vibe_voice_source(proj, inp, film_meta_dict)
    if not has_video:
        mix = _render_audio_master(
            inp, duration, film_meta_dict, meta.get("sfx") or [],
            proj / "output" / "mixed_audio_preview.wav", proj=proj,
        )
        _write_preview_launcher(proj, width=out_w, height=out_h, media=mix)
        preview_mix_rel = "output/mixed_audio_preview.wav"
    vibe_manifest = {
        "engine": "vibe",
        "project": proj.name,
        "duration": round(float(duration), 3),
        "has_video": bool(has_video),
        "audio_mode": str(film_meta_dict.get("audioMode") or ("voice" if voice_src is not None else "bgm_direct")),
        "voice_file": voice_src.name if (voice_src is not None and not has_video) else "",
        "subtitles_count": len(meta.get("subtitles") or []),
        "meta": film_meta_dict,
        "sfx": meta.get("sfx") or [],
        "preview_sheet": "output/preview_sheet.jpg",
        "preview_mix_path": preview_mix_rel,
    }
    (proj / "output" / "vibe_audio_manifest.json").write_text(
        json.dumps(vibe_manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    canvas.save(sheet_p, quality=92)
    print(f"[preview] Rendered {len(thumbs)} frames in {time.perf_counter() - t0:.1f}s -> {sheet_p}")


# -----------------------------------------------------------------------------
# 4. AUDIO MASTER: Denoised Voice + Ducked BGM + 0ms-Locked Film SFX
# -----------------------------------------------------------------------------
def _load_wav_stereo(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    if sw == 2:
        data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sw == 4:
        data = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        data = np.frombuffer(raw, dtype=np.uint8).astype(np.float32) / 128.0 - 1.0
    if ch == 1:
        data = np.stack([data, data], axis=1)
    else:
        data = data.reshape(-1, ch)[:, :2]
    if sr != SAMPLE_RATE:
        n_new = max(1, int(round(data.shape[0] * SAMPLE_RATE / sr)))
        xp = np.linspace(0, 1, data.shape[0])
        x = np.linspace(0, 1, n_new)
        data = np.stack([np.interp(x, xp, data[:, 0]), np.interp(x, xp, data[:, 1])], axis=1).astype(np.float32)
    return data


def _resolve_sfx_file(name: str, proj: Path | None = None) -> Path | None:
    raw = str(name or "").strip()
    if not raw:
        return None
    direct = Path(raw)
    if direct.is_file():
        return direct
    if proj is not None:
        rel = (proj / raw).resolve()
        if rel.is_file():
            return rel
    clean = raw.replace(".wav", "").strip()
    dirs: list[Path] = []
    if proj is not None:
        dirs.append(proj / "assets" / "sfx")
    dirs.extend([ASSETS_AUDIO_CUSTOM_DIR, ASSETS_AUDIO_V3_DIR])
    for d in dirs:
        p = d / f"{clean}.wav"
        if p.is_file():
            return p
    return None


def _audio_resolve_bgm_file(bgm_name: str, proj: Path | None = None) -> tuple[Path | None, bool]:
    """Resolve BGM with custom real-track priority (ASSETS_AUDIO_CUSTOM_DIR -> ASSETS_AUDIO_V3_DIR fallback)."""
    from koubo.audio import resolve_bgm_file

    return resolve_bgm_file(
        bgm_name,
        custom_dir=ASSETS_AUDIO_CUSTOM_DIR,
        audio_dir=ASSETS_AUDIO_V3_DIR,
        project_dir=proj,
        warn_on_fallback=True,
    )


def _audio_expand_vibe_sfx_cues(sfx_cues: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Expand Vibe SFX cues supporting single cues, recipe, steps (burst), and layers (compound)."""
    from koubo.audio import RECIPES

    out: list[dict[str, Any]] = []
    for idx, cue in enumerate(sfx_cues or []):
        if not isinstance(cue, dict):
            continue
        base_t = float(cue.get("t", 0.0))
        recipe_id = str(cue.get("recipe") or "").strip()
        recipe = RECIPES.get(recipe_id) if recipe_id else None
        base_vol = float(cue.get("gain", cue.get("vol", cue.get("volume", (recipe or {}).get("gain", 0.32)))))

        raw_layers = cue.get("layers")
        if isinstance(raw_layers, list) and raw_layers:
            for lay in raw_layers:
                if not isinstance(lay, dict):
                    continue
                out.append({
                    "t": base_t + float(lay.get("offset_ms", 0.0)) / 1000.0,
                    "name": str(lay.get("name") or lay.get("sfx") or ""),
                    "vol": float(lay.get("gain", lay.get("vol", lay.get("volume", base_vol)))),
                    "pan": float(lay.get("pan", cue.get("pan", 0.0))),
                    "rate": float(lay.get("rate", cue.get("rate", 1.0))),
                    "align": lay.get("align", cue.get("align")),
                    "lead_ms": float(lay.get("lead_ms", 0.0)),
                    "band": lay.get("band"),
                })
            continue

        if recipe is not None and recipe.get("kind") == "compound":
            card_index = int(cue.get("card_index", 0))
            gain_mult = (10.0 ** (float(recipe.get("second_card_db", -3.0)) / 20.0)) ** card_index if card_index > 0 else 1.0
            rate_mult = (float(recipe.get("second_card_rate", 1.05)) ** card_index) if card_index > 0 else 1.0
            pan_shift = float(recipe.get("second_card_pan_offset", 0.22)) * card_index if card_index > 0 else 0.0
            for lay in recipe.get("layers") or []:
                out.append({
                    "t": base_t + float(lay.get("offset_ms", 0.0)) / 1000.0,
                    "name": str(lay.get("name") or ""),
                    "fallback": str(lay.get("fallback") or ""),
                    "vol": float(lay.get("gain", 0.55)) * 0.55 * gain_mult,
                    "pan": float(np.clip(float(lay.get("pan", 0.0)) + pan_shift, -1.0, 1.0)),
                    "rate": float(lay.get("rate", 1.0)) * rate_mult,
                    "align": cue.get("align", lay.get("align", "peak")),
                    "lead_ms": float(cue.get("lead_ms", 0.0)),
                    "band": lay.get("band"),
                })
            continue

        raw_steps = cue.get("steps")
        if isinstance(raw_steps, list) and raw_steps:
            max_s = min(6, int((recipe or {}).get("max_steps", 6)))
            slot = str(cue.get("name") or cue.get("sfx") or (recipe or {}).get("slot") or "micro_pop_soft")
            ramp = float(cue.get("pitch_ramp_pct", (recipe or {}).get("pitch_ramp_pct", 3.0)))
            pan_alt = float(cue.get("pan_alt", (recipe or {}).get("pan_alt", 0.18)))
            lead_ms = float(cue.get("lead_ms", (recipe or {}).get("lead_ms", -10.0)))
            for s_i, st_t in enumerate(raw_steps[:max_s]):
                out.append({
                    "t": float(st_t),
                    "name": slot,
                    "vol": base_vol,
                    "pan": (-pan_alt if s_i % 2 == 0 else pan_alt),
                    "rate": float(cue.get("rate", 1.0)) * (1.0 + s_i * ramp / 100.0),
                    "align": cue.get("align", (recipe or {}).get("align", "peak")),
                    "lead_ms": lead_ms,
                    "band": (recipe or {}).get("band", "air"),
                })
            continue

        out.append({
            "t": base_t,
            "name": str(cue.get("name") or cue.get("sfx") or (recipe or {}).get("slot") or ""),
            "fallback": str((recipe or {}).get("fallback_slot") or ""),
            "vol": base_vol,
            "pan": float(cue.get("pan", 0.0)),
            "rate": float(cue.get("rate", 1.0)),
            "align": cue.get("align", (recipe or {}).get("align")),
            "lead_ms": cue.get("lead_ms", (recipe or {}).get("lead_ms")),
            "band": cue.get("band") or (recipe or {}).get("band"),
        })
    return out


def _extract_stereo_audio(src_path: Path, n_samples: int) -> np.ndarray:
    """Extract clean lossless stereo float32 PCM from any WAV/MP4/MP3 at SAMPLE_RATE."""
    if src_path.suffix.lower() == ".wav":
        data = _load_wav_stereo(src_path)
    else:
        ffmpeg_bin, _ = resolve_ffmpeg_binaries()
        cmd = [
            ffmpeg_bin, "-v", "error", "-i", str(src_path),
            "-ac", "2", "-ar", str(SAMPLE_RATE), "-f", "f32le", "pipe:1",
        ]
        raw = subprocess.check_output(cmd)
        data = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()
    if data.shape[0] < n_samples:
        data = np.pad(data, ((0, n_samples - data.shape[0]), (0, 0)))
    else:
        data = data[:n_samples]
    return data.astype(np.float32)


def _render_audio_master(
    inp: Path,
    duration: float,
    meta: dict[str, Any],
    sfx_cues: list[dict[str, Any]],
    out_wav: Path,
    proj: Path | None = None,
) -> Path:
    from koubo.audio import (
        MASTER_PROFILES,
        _SFX_BAND_MAP,
        _apply_haas_widening,
        _apply_sfx_band_separation_eq,
        _apply_sfx_voice_carve_eq,
        _apply_vocal_pocket_eq,
        _compute_voice_activity,
        _soft_peak_limit,
        analyze_beat_grid,
        calibrate_master_loudness,
        compute_lookahead_ducking_envelope,
        get_sfx_peak_time,
    )

    n_samples = int(round(duration * SAMPLE_RATE))
    raw_audio_mode = str((meta or {}).get("audioMode") or "").strip().lower()
    voice_src = _resolve_vibe_voice_source(proj, inp, meta)
    voice_activity: np.ndarray | None = None
    beat_grid_beats: list[float] = []

    use_bgm_direct = (raw_audio_mode == "bgm_direct") or (raw_audio_mode == "" and voice_src is None)
    if use_bgm_direct:
        # Direct full-fidelity stereo BGM mode (zero voice denoising, zero extra BGM overlay)
        bgm_rel = str((meta or {}).get("bgmFile") or "").strip()
        bgm_src = (proj / bgm_rel) if (proj is not None and bgm_rel) else inp
        if not bgm_src.is_file() and proj is not None:
            tl_p = proj / "timeline.json"
            if tl_p.is_file():
                try:
                    tl_bgm = str(json.loads(tl_p.read_text(encoding="utf-8")).get("bgm_file") or "").strip()
                    if tl_bgm and (proj / tl_bgm).is_file():
                        bgm_src = proj / tl_bgm
                except Exception:
                    pass
        if not bgm_src.is_file() and inp.is_file():
            bgm_src = inp
        if not bgm_src.is_file():
            # 无音频源时兜底静音轨，保证纯画面动效片仍可顺利输出
            mix = np.zeros((n_samples, 2), dtype=np.float32)
            bgm_name = "silent"
        else:
            bgm_gain = float((meta or {}).get("bgmGain", 0.96))
            mix = _extract_stereo_audio(bgm_src, n_samples) * bgm_gain
            bgm_name = bgm_src.name
        audio_mode = "bgm_direct"
        if bool((meta or {}).get("snapSfxToBeats", False)) and np.any(mix):
            bg = analyze_beat_grid(mix, sr=SAMPLE_RATE)
            beat_grid_beats = list(bg.get("beats") or [])
    else:
        if voice_src is None or not voice_src.is_file():
            raise FileNotFoundError(
                f"audioMode='{raw_audio_mode or 'voice'}' 需要有效人声音源（voice_master.wav / meta.voiceFile / input.mp4）"
            )
        audio_mode = "voice"
        # 1) Denoised & calibrated voice (supports standalone TTS WAV or talking-head video)
        voice_mono = extract_mastered_voice(voice_src, duration=duration)
        if voice_mono.ndim == 2:
            voice_mono = voice_mono.mean(axis=1)
        if voice_mono.shape[0] < n_samples:
            voice_mono = np.pad(voice_mono, (0, n_samples - voice_mono.shape[0]))
        else:
            voice_mono = voice_mono[:n_samples]
        voice_stereo = np.stack([voice_mono, voice_mono], axis=1).astype(np.float32)
        voice_activity = _compute_voice_activity(voice_stereo, SAMPLE_RATE)
        mix = voice_stereo.copy()

        # 2) Custom-first real BGM + Vocal Pocket EQ + 40ms look-ahead pause-aware ducking + strategic silence ranges
        bgm_name = (meta or {}).get("bgm", "bgm_groove_tech")
        if bgm_name and bgm_name != "none":
            bgm_path, is_synth_fb = _audio_resolve_bgm_file(str(bgm_name), proj=proj)
            if bgm_path is not None and bgm_path.is_file():
                bgm = _load_wav_stereo(bgm_path) if bgm_path.suffix.lower() == ".wav" else _extract_stereo_audio(bgm_path, n_samples)
                if bgm.shape[0] < n_samples:
                    reps = math.ceil(n_samples / max(1, bgm.shape[0]))
                    bgm = np.tile(bgm, (reps, 1))
                bgm = bgm[:n_samples].astype(np.float32)
                bgm_rms = float(np.sqrt(np.mean(bgm * bgm)) + 1e-9)
                base_bgm_gain = float((meta or {}).get("bgmGain", 0.068)) * float(np.clip(0.16 / bgm_rms, 0.45, 2.0))
                fade_in_s = float((meta or {}).get("bgmFadeInSec", 0.15))
                duck_env, sr_mask = compute_lookahead_ducking_envelope(
                    voice_stereo,
                    SAMPLE_RATE,
                    base_vol=base_bgm_gain,
                    fade_in_sec=fade_in_s,
                    return_showreel_mask=True,
                )
                # Optional golden-quote strategic BGM silence ranges: [[t0, t1], ...]
                silence_ranges = (meta or {}).get("bgmSilenceRanges") or []
                if isinstance(silence_ranges, list) and silence_ranges:
                    fade_n = max(1, int(round(0.12 * SAMPLE_RATE)))
                    for rng in silence_ranges:
                        if not isinstance(rng, (list, tuple)) or len(rng) < 2:
                            continue
                        i0 = max(0, min(n_samples, int(round(float(rng[0]) * SAMPLE_RATE))))
                        i1 = max(i0, min(n_samples, int(round(float(rng[1]) * SAMPLE_RATE))))
                        if i1 <= i0:
                            continue
                        duck_env[i0:i1] = 0.0
                        fi0 = max(0, i0 - fade_n)
                        if i0 > fi0:
                            ramp = np.linspace(1.0, 0.0, i0 - fi0, dtype=np.float32)[:, None]
                            duck_env[fi0:i0] *= ramp
                        fo1 = min(n_samples, i1 + fade_n)
                        if fo1 > i1:
                            ramp = np.linspace(0.0, 1.0, fo1 - i1, dtype=np.float32)[:, None]
                            duck_env[i1:fo1] *= ramp
                bgm_pocket = _apply_vocal_pocket_eq(bgm, SAMPLE_RATE)
                bgm_blended = bgm_pocket * (1.0 - sr_mask) + bgm * sr_mask
                mix += (bgm_blended * duck_env).astype(np.float32)
                if is_synth_fb:
                    bgm_name = f"{bgm_path.stem}(v3-fallback)"
                else:
                    bgm_name = bgm_path.name

    # 3) Peak-aligned & anticipation-led real CC0 Foley micro-SFX (supports burst/compound/recipes)
    sfx_bus = np.zeros_like(mix, dtype=np.float32)
    placed = 0
    # The action list comes from the motion plan, independently of the supplied SFX.
    actions = (meta or {}).get("soundActions") or []
    peaks: list[tuple[str, float]] = []
    expanded_cues = _audio_expand_vibe_sfx_cues(sfx_cues)
    for cue in expanded_cues:
        anchor_t = float(cue.get("t", 0.0))
        if beat_grid_beats and anchor_t > 0.0:
            nearest = min(beat_grid_beats, key=lambda b: abs(b - anchor_t))
            if abs(nearest - anchor_t) <= 0.12:
                anchor_t = nearest
        name = str(cue.get("name", ""))
        vol = float(cue.get("vol", 0.32))
        pan = max(-1.0, min(1.0, float(cue.get("pan", 0.0))))
        rate = max(0.5, min(2.0, float(cue.get("rate", 1.0))))
        p = _resolve_sfx_file(name, proj=proj)
        if not p and cue.get("fallback"):
            p = _resolve_sfx_file(str(cue["fallback"]), proj=proj)
        if not p or anchor_t < 0 or anchor_t >= duration:
            continue

        sfx = _load_wav_stereo(p)
        peak_t = get_sfx_peak_time(p, custom_dir=ASSETS_AUDIO_CUSTOM_DIR, audio_dir=ASSETS_AUDIO_V3_DIR)
        eff_peak_t = peak_t / rate

        req_align = cue.get("align")
        if req_align in ("peak", "start"):
            eff_align = req_align
        else:
            eff_align = "peak" if peak_t > 0.04 else "start"

        raw_lead = cue.get("lead_ms")
        if raw_lead is not None:
            eff_lead_ms = float(raw_lead)
        elif eff_align == "peak":
            eff_lead_ms = -20.0
        else:
            eff_lead_ms = 0.0

        place_t = anchor_t + (eff_lead_ms / 1000.0) - (eff_peak_t if eff_align == "peak" else 0.0)

        band = str(cue.get("band") or _SFX_BAND_MAP.get(name, "air"))
        sfx = _apply_haas_widening(sfx, SAMPLE_RATE, delay_ms=4.2, band=band)
        if abs(rate - 1.0) > 0.01 and sfx.shape[0] > 64:
            n_new = max(64, int(round(sfx.shape[0] / rate)))
            xp = np.linspace(0, 1, sfx.shape[0])
            x = np.linspace(0, 1, n_new)
            sfx = np.stack([np.interp(x, xp, sfx[:, 0]), np.interp(x, xp, sfx[:, 1])], axis=1).astype(np.float32)
        if audio_mode != "bgm_direct":
            sfx = _apply_sfx_band_separation_eq(sfx, band, SAMPLE_RATE)

        if place_t < 0.0:
            trim_i = int(round(-place_t * SAMPLE_RATE))
            if trim_i >= sfx.shape[0]:
                continue
            sfx = sfx[trim_i:]
            place_t = 0.0

        # Equal-power stereo pan so dealt cards snap Left/Right matching screen trajectory!
        ang = (pan + 1.0) * (math.pi * 0.25)
        g_l = math.cos(ang) * 1.41421356 * vol
        g_r = math.sin(ang) * 1.41421356 * vol
        start_i = int(round(place_t * SAMPLE_RATE))
        end_i = min(n_samples, start_i + sfx.shape[0])
        if end_i > start_i:
            seg = sfx[: end_i - start_i]
            if actions:
                levels = np.max(np.abs(seg * (g_l, g_r)), axis=1)
                peak = int(np.argmax(levels))
                if levels[peak] >= 1 / 32768:
                    peaks.append((p.stem, (start_i + peak) / SAMPLE_RATE))
            if voice_activity is not None:
                act_s = voice_activity[start_i:end_i]
                duck_s = (1.0 - 0.42 * act_s)
                sfx_bus[start_i:end_i, 0] += seg[:, 0] * g_l * duck_s
                sfx_bus[start_i:end_i, 1] += seg[:, 1] * g_r * duck_s
            else:
                sfx_bus[start_i:end_i, 0] += seg[:, 0] * g_l
                sfx_bus[start_i:end_i, 1] += seg[:, 1] * g_r
            placed += 1

    for action in actions:
        name = Path(action["name"]).stem
        start, end = float(action["start"]), float(action["end"])
        if not any(slot == name and start <= t <= end for slot, t in peaks):
            raise ValueError(f"动作缺声或峰值错位: {action['action']} / {name} ({start}–{end}s)")

    if placed > 0:
        if audio_mode != "bgm_direct":
            sfx_bus = _apply_sfx_voice_carve_eq(sfx_bus, SAMPLE_RATE)
        mix += sfx_bus

    # 4) EBU R128 mastering (optional override via meta.masterProfile) + safe True Peak ceiling
    req_profile = str((meta or {}).get("masterProfile") or ("music_showcase" if audio_mode == "bgm_direct" else "viral_explainer")).lower().strip()
    if req_profile in MASTER_PROFILES and not bool((meta or {}).get("skipLoudness", False)):
        mix, _ = calibrate_master_loudness(mix, SAMPLE_RATE, profile=req_profile)
    else:
        mix = _soft_peak_limit(mix, ceiling_lin=0.89)

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.clip(mix * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())
    print(f"[audio] Mastered ({audio_mode}/{req_profile}) + {bgm_name} + {placed} peak-aligned SFX -> {out_wav}")
    return out_wav


# -----------------------------------------------------------------------------
# 5. RENDER: Deterministic 60fps Time-Locked Capture -> NVENC Final MP4
# -----------------------------------------------------------------------------
def _render_frame_shard(
    proj: Path,
    inp: Path,
    matte_path: Path,
    out_mp4: Path,
    *,
    start_frame: int,
    end_frame: int,
    out_fps: float,
    out_w: int,
    out_h: int,
    use_cpu: bool,
    shard_tag: str = "",
    meta_out: Path | None = None,
) -> dict[str, Any]:
    has_video = inp.is_file()
    cap = cv2.VideoCapture(str(inp)) if has_video else None
    src_fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0) if cap is not None else out_fps
    mattes = _MatteReader(matte_path)

    start_src_idx = max(0, int(math.floor((start_frame / out_fps) * src_fps + 1e-6)))
    if cap is not None and start_src_idx > 0:
        cap.set(cv2.CAP_PROP_POS_FRAMES, start_src_idx)
    cur_src_idx = start_src_idx - 1
    cur_pres_bgr = None

    # Skip decoding video frames on pure-3D virtual avatar frames ("full") or pure-BGM mode for max speed!
    def get_source_pair(t_sec: float, pm: str) -> tuple[np.ndarray | None, np.ndarray | None]:
        nonlocal cur_src_idx, cur_pres_bgr
        if pm == "full" or cap is None:
            return None, None
        target_idx = max(0, int(math.floor(t_sec * src_fps + 1e-6)))
        while cur_src_idx < target_idx:
            ok, frame = cap.read()
            if not ok:
                break
            cur_pres_bgr = frame
            cur_src_idx += 1
        return cur_pres_bgr, mattes.read(cur_src_idx, pm) if cur_pres_bgr is not None else None

    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    if use_cpu:
        enc_args = ["-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p"]
    else:
        from koubo.compose import _resolve_h264_encoder

        _, detected_args = _resolve_h264_encoder(ffmpeg_bin, fast=False)
        enc_args = [*detected_args, "-pix_fmt", "yuv420p"]

    ff_proc = subprocess.Popen(
        [
            ffmpeg_bin, "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{out_w}x{out_h}", "-r", f"{out_fps:.6f}",
            "-i", "pipe:0",
            *enc_args,
            str(out_mp4),
        ],
        stdin=subprocess.PIPE,
        bufsize=1024 * 1024 * 8,
    )
    vignette = _build_vignette_mask(out_w, out_h)
    t0 = time.perf_counter()
    count = end_frame - start_frame

    with sync_playwright() as pw:
        browser, page, cdp, film_meta = _open_stage_page(
            pw, proj, out_w, out_h, external_sub=True, fps=int(round(out_fps))
        )
        if meta_out is not None:
            meta_out.parent.mkdir(parents=True, exist_ok=True)
            tmp_m = meta_out.with_suffix(".tmp")
            tmp_m.write_text(json.dumps(film_meta, ensure_ascii=False), encoding="utf-8")
            tmp_m.replace(meta_out)
        try:
            sub_cache = _build_subtitle_cache(
                page,
                film_meta.get("subtitles") or [],
                out_w,
                out_h,
                subtitle_style=(film_meta.get("meta") or {}).get("subtitleStyle"),
            )
            # Playwright page.screenshot(omit_background=True) resets CDP background override to opaque white!
            cdp.send("Emulation.setDefaultBackgroundColorOverride", {"color": {"r": 0, "g": 0, "b": 0, "a": 0}})
            times = [i / out_fps for i in range(start_frame, end_frame)]
            plans = page.evaluate("(ts) => ts.map(t => window.__vibeFramePlan(t))", times)

            for local_i, t in enumerate(times):
                plan = plans[local_i]
                pm = "full" if not has_video else plan.get("passMode", "sandwich")
                pres_bgr, matte_gray = get_source_pair(t, pm)
                back_bgra, front_bgra, full_bgr = _capture_passes(page, cdp, t, pm)

                comp = _compose_ar_frame(
                    pres_bgr, matte_gray, out_w=out_w, out_h=out_h,
                    plan=plan, vignette=vignette,
                    back_bgra=back_bgra, front_bgra=front_bgra, full_bgr=full_bgr,
                    t=t, sub_cache=sub_cache,
                )
                assert ff_proc.stdin is not None
                ff_proc.stdin.write(memoryview(np.ascontiguousarray(comp)))

                if (local_i + 1) % max(1, int(out_fps * 2)) == 0 or local_i == count - 1:
                    elapsed = time.perf_counter() - t0
                    fps_eff = (local_i + 1) / max(elapsed, 1e-3)
                    prefix = f"[{shard_tag}] " if shard_tag else ""
                    print(f"  {prefix}frame {local_i+1:4d}/{count} (t={t:05.2f}s) | {fps_eff:.1f} fps | {elapsed:.1f}s", flush=True)
        finally:
            browser.close()

    if cap is not None:
        cap.release()
    mattes.release()
    if ff_proc.stdin:
        ff_proc.stdin.close()
    rc = ff_proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg video encode failed (exit {rc})")
    return film_meta


def cmd_render(args: argparse.Namespace) -> None:
    proj = _ensure_project(args.project)
    inp = proj / "input.mp4"
    matte_path = proj / "cache" / "matte.mp4"
    out_dir = proj / "output"
    out_dir.mkdir(parents=True, exist_ok=True)

    is_shard = bool(args.frame_range and args.shard_out)
    if not is_shard and not getattr(args, "skip_gate", False):
        preview_sheet = out_dir / "preview_sheet.jpg"
        if not preview_sheet.is_file():
            print(
                "[GATE BLOCKED] 尚未生成关键帧预览拼图，禁止直接整片渲染！\n"
                f"  1. 请先确认已向用户呈报分镜/动效策划方案（如 {proj / 'plan.md'}）并获得拍板；\n"
                f"  2. 运行预览抽帧: python vibe.py preview {args.project}\n"
                f"  3. 将生成的 {preview_sheet} 发给用户验收确认后，再附加 --approved 渲染\n"
                "     （仅当用户原话明确要求“跳过确认/直接渲染出片”时，方可使用 --skip-gate）。",
                file=sys.stderr,
            )
            sys.exit(2)
        if not getattr(args, "approved", False):
            print(
                "[GATE BLOCKED] 整片渲染前必须经用户验收预览图并明确拍板！\n"
                f"  - 请先向用户展示完整分镜/动画策划方案与预览拼图: {preview_sheet}\n"
                "  - 结束本轮等待用户回复确认或提出修改意见；\n"
                f"  - 获用户确认后，再运行: python vibe.py render {args.project} --approved\n"
                "    （“文案/动效你来安排”属于创意委托而非免确认豁免；仅用户原话明确要求跳过确认时可使用 --skip-gate）。",
                file=sys.stderr,
            )
            sys.exit(2)

    out_fps = float(args.fps)
    out_w, out_h = args.width, args.height
    if inp.is_file():
        duration = float(probe_video(inp)["duration"])
        pre_meta = None
    else:
        # 纯音乐无原片模式：优先从 timeline.json 或一次性探测 film.js 获取时长
        pre_meta: dict[str, Any] | None = None
        try:
            duration = _resolve_vibe_duration(proj, inp, None)
        except FileNotFoundError:
            with sync_playwright() as pw:
                b, _, _, pre_meta = _open_stage_page(pw, proj, out_w, out_h, external_sub=True, fps=int(round(out_fps)))
                b.close()
            duration = _resolve_vibe_duration(proj, inp, pre_meta)
    total_frames = int(round(duration * out_fps))

    # 实拍空镜防绕过门禁：禁止拿 Vibe 纯 3D 管线替口播/解说视频静默跳过实拍空镜
    # 仅当用户显式批准纯 3D 豁免（meta.brollWaiver.approvedByUser=true + reason>=6字）或 --skip-gate 时放行
    is_voiceover_explainer = (not inp.is_file()) and (
        (proj / "voice_master.wav").is_file() or (proj / "subtitles.json").is_file()
    )
    if not is_shard and not getattr(args, "skip_gate", False) and is_voiceover_explainer and duration >= 20.0:
        if pre_meta is None:
            with sync_playwright() as pw:
                b, _, _, pre_meta = _open_stage_page(pw, proj, out_w, out_h, external_sub=True, fps=int(round(out_fps)))
                b.close()
        fm_meta = (pre_meta or {}).get("meta") if isinstance(pre_meta, dict) else {}
        waiver = (fm_meta or {}).get("brollWaiver") or (fm_meta or {}).get("broll_waiver") or {}
        waiver_ok = (
            isinstance(waiver, dict)
            and (waiver.get("approvedByUser") is True or waiver.get("approved_by_user") is True)
            and len(str(waiver.get("reason") or "").strip()) >= 6
        )
        if not waiver_ok:
            print(
                "[BROLL GATE BLOCKED] 检测到配音解说类长片尝试在 Vibe 纯 3D 管线零实拍出片！\n"
                "  - 依据最高原则（强抓注意力 × 最低完播门槛），配音解说/工具科普片默认必须包含贴题实拍空镜（建议走混合制管线 make_video.py）。\n"
                "  - 仅当用户明确要求纯 3D 概念片时，方可在 film.js 的 meta.brollWaiver 中填写 { approvedByUser: true, reason: '...' } 放行。",
                file=sys.stderr,
            )
            sys.exit(2)

    # Worker shard mode (invoked internally by parent parallel orchestrator)
    if is_shard:
        s_str, e_str = args.frame_range.split(":")
        meta_out_p = Path(args.meta_out) if args.meta_out else None
        meta = _render_frame_shard(
            proj, inp, matte_path, Path(args.shard_out),
            start_frame=int(s_str), end_frame=int(e_str),
            out_fps=out_fps, out_w=out_w, out_h=out_h,
            use_cpu=args.cpu, shard_tag=f"shard {s_str}-{e_str}",
            meta_out=meta_out_p,
        )
        return

    t0 = time.perf_counter()
    workers = max(1, min(int(args.workers), 6))
    if total_frames < 120:
        workers = 1
    print(f"[render] Deterministic {out_w}x{out_h} @ {out_fps:.0f}fps ({total_frames} frames, {duration:.2f}s, {workers} workers)")

    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    video_only = out_dir / "_video_silent.mp4"
    master_wav = out_dir / "master_audio.wav"
    film_meta: dict[str, Any] = {}
    audio_rendered = False

    if workers == 1:
        film_meta = _render_frame_shard(
            proj, inp, matte_path, video_only,
            start_frame=0, end_frame=total_frames,
            out_fps=out_fps, out_w=out_w, out_h=out_h,
            use_cpu=args.cpu,
        )
    else:
        shards_dir = proj / "cache" / "shards"
        shards_dir.mkdir(parents=True, exist_ok=True)
        meta_json = shards_dir / "film_meta.json"
        if meta_json.is_file():
            meta_json.unlink()
        chunk = math.ceil(total_frames / workers)
        procs: list[tuple[subprocess.Popen, Path]] = []
        for w_idx in range(workers):
            f0 = w_idx * chunk
            f1 = min(total_frames, f0 + chunk)
            if f0 >= f1:
                continue
            shard_mp4 = shards_dir / f"shard_{w_idx:02d}.mp4"
            cmd = [
                sys.executable, str(Path(__file__).resolve()),
                "render", str(proj),
                "--fps", str(out_fps),
                "--width", str(out_w),
                "--height", str(out_h),
                "--workers", "1",
                "--frame-range", f"{f0}:{f1}",
                "--shard-out", str(shard_mp4),
            ]
            if w_idx == 0:
                cmd.extend(["--meta-out", str(meta_json)])
            if args.cpu:
                cmd.append("--cpu")
            procs.append((subprocess.Popen(cmd), shard_mp4))

        # 父进程等待 shard_00 写出 film_meta.json 后，与渲染子进程并发执行音频母带处理
        audio_pool: concurrent.futures.ThreadPoolExecutor | None = None
        audio_fut: concurrent.futures.Future[Path] | None = None
        shard_files: list[Path] = []
        try:
            for p, sp in procs:
                while p.poll() is None:
                    if audio_fut is None and meta_json.is_file():
                        try:
                            film_meta = json.loads(meta_json.read_text(encoding="utf-8"))
                            audio_pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
                            audio_fut = audio_pool.submit(
                                _render_audio_master,
                                inp,
                                duration,
                                film_meta.get("meta") or {},
                                film_meta.get("sfx") or [],
                                master_wav,
                                proj=proj,
                            )
                        except Exception:
                            pass
                    time.sleep(0.15)
                if p.returncode != 0:
                    raise RuntimeError(f"Render worker failed (exit {p.returncode}) for {sp}")
                shard_files.append(sp)

            if meta_json.is_file() and not film_meta:
                film_meta = json.loads(meta_json.read_text(encoding="utf-8"))
            if audio_fut is not None:
                audio_fut.result()
                audio_rendered = True
        finally:
            if audio_pool is not None:
                audio_pool.shutdown(wait=True)

        concat_txt = shards_dir / "concat.txt"
        concat_txt.write_text(
            "\n".join(f"file '{str(sp.resolve()).replace(chr(39), chr(39)+chr(92)+chr(39)+chr(39))}'" for sp in shard_files),
            encoding="utf-8",
        )
        subprocess.check_call([
            ffmpeg_bin, "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-c", "copy", str(video_only),
        ])

    # Master audio & mux final MP4
    if not audio_rendered:
        _render_audio_master(inp, duration, film_meta.get("meta") or {}, film_meta.get("sfx") or [], master_wav, proj=proj)

    final_mp4 = out_dir / "final.mp4"
    subprocess.check_call([
        ffmpeg_bin, "-y", "-v", "error",
        "-i", str(video_only), "-i", str(master_wav),
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
        str(final_mp4),
    ])
    video_only.unlink(missing_ok=True)
    _write_speech_stage_data(proj)
    _write_preview_launcher(proj, width=out_w, height=out_h, media=inp if inp.is_file() else master_wav)

    try:
        if proj.parent.resolve() == (ROOT / "projects").resolve():
            sync_finished_videos_archive(only_project=proj.name)
    except Exception:
        pass

    dt = time.perf_counter() - t0
    fprobe = probe_video(final_mp4)
    print(
        f"[render] COMPLETE in {dt:.1f}s ({total_frames / max(dt, 1e-3):.1f} eff fps) -> {final_mp4}\n"
        f"         Spec: {fprobe['width']}x{fprobe['height']} @ {fprobe['fps']}fps, {fprobe['duration']:.2f}s"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Vibe Motion — Clean 3D Video Pipeline")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_track = sub.add_parser("track", help="Recover a 3D camera, support planes and optional foreground mask")
    p_track.add_argument("project")
    p_track.add_argument("--input", help="Source video to copy into the project")
    p_track.add_argument("--solver", choices=("auto", "colmap", "opencv"), default="auto")
    p_track.add_argument("--max-frames", type=int, default=180)
    p_track.add_argument("--max-size", type=int, default=1280)
    p_track.add_argument("--fov", type=float, help="Vertical field of view in degrees")
    p_track.add_argument("--plane-span", type=float, default=.65, help="Desk span in metres")
    p_track.add_argument("--occluder-box", type=_parse_occluder_box, metavar="x,y,w,h")
    p_track.add_argument("--occluder-frame", type=int, default=0)
    p_track.set_defaults(func=cmd_track)

    p_an = sub.add_parser("analyze", help="Extract Whisper/speech clock, vocal accents, gesture cues & smoothed matte")
    p_an.add_argument("project", help="Project folder (e.g., projects/vibe_demo)")
    p_an.add_argument("--input", help="Source video or BGM path to copy into project")
    p_an.add_argument("--voice", help="Standalone narration audio (WAV/MP3) for script-driven 3D without presenter video")
    p_an.add_argument("--force", action="store_true", help="Recompute person matte even if cached")
    p_an.set_defaults(func=cmd_analyze)

    p_vo = sub.add_parser("voice", help="Generate Doubao Seed Audio 1.5 narration + word-level speech skeleton for 3D film")
    p_vo.add_argument("project", help="Project folder (e.g., projects/my_3d_story)")
    p_vo.add_argument("--script", help="Path to Markdown/text script file")
    p_vo.add_argument("--text", help="Direct narration copy text")
    p_vo.add_argument("--voice", default="yunzhou", help=f"Voice preset ({', '.join(ARK_PRESET_VOICES)}) or speaker:// URL")
    p_vo.add_argument("--style", default="blogger_sharp", choices=list(VOICE_STYLE_PRESETS.keys()), help="Voice acting style preset")
    p_vo.add_argument("--prompt", default=None, help="Custom voice director prompt")
    p_vo.add_argument("--rate", type=int, default=0, help="Speech rate (-50..100)")
    p_vo.add_argument("--loudness", type=int, default=0, help="Loudness rate (-50..100)")
    p_vo.add_argument("--pitch", type=int, default=0, help="Pitch rate (-12..12)")
    p_vo.add_argument("--max-chars", type=int, default=16, help="Max subtitle chars per line")
    p_vo.add_argument("--aspect", default="16:9", help="Canvas aspect (16:9 or 9:16)")
    p_vo.add_argument("--no-backup", action="store_true", help="Skip backing up existing voiceover files")
    p_vo.set_defaults(func=cmd_voice)

    p_pr = sub.add_parser("preview", help="Render fast composited keyframe sheet for visual review")
    p_pr.add_argument("project")
    p_pr.add_argument("--times", default="", help="Comma-separated timestamps in seconds")
    p_pr.add_argument("--width", type=int, default=1920)
    p_pr.add_argument("--height", type=int, default=1080)
    p_pr.set_defaults(func=cmd_preview)

    p_re = sub.add_parser("render", help="Render deterministic 60fps MP4 with AR sandwich & 0ms SFX master")
    p_re.add_argument("project")
    p_re.add_argument("--fps", type=float, default=60.0)
    p_re.add_argument("--width", type=int, default=1920)
    p_re.add_argument("--height", type=int, default=1080)
    p_re.add_argument("--workers", type=int, default=4, help="Parallel Chromium GPU capture workers (default 4)")
    p_re.add_argument("--cpu", action="store_true", help="Force libx264 CPU encoding instead of NVENC")
    p_re.add_argument("--approved", action="store_true", help="Confirm user has reviewed the plan & preview_sheet.jpg and approved rendering")
    p_re.add_argument("--skip-gate", action="store_true", help="Bypass preview/approval gate ONLY when user explicitly asked to skip confirmation")
    p_re.add_argument("--frame-range", default="", help=argparse.SUPPRESS)
    p_re.add_argument("--shard-out", default="", help=argparse.SUPPRESS)
    p_re.add_argument("--meta-out", default="", help=argparse.SUPPRESS)
    p_re.set_defaults(func=cmd_render)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
