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
import json
import math
import os
import shutil
import subprocess
import sys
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
from koubo.probe import probe_video
from koubo.segment import PersonSegmenter

VIBE_DIR = ROOT / "vibe"
STAGE_HTML = VIBE_DIR / "stage.html"
SAMPLE_RATE = 48000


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
def _compute_audio_peaks(video_path: Path, duration: float) -> list[dict[str, float]]:
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    cmd = [
        ffmpeg_bin, "-v", "error", "-i", str(video_path),
        "-ac", "1", "-ar", "16000", "-f", "f32le", "pipe:1",
    ]
    raw = subprocess.check_output(cmd)
    samples = np.frombuffer(raw, dtype=np.float32)
    if samples.size < 1600:
        return []
    hop = 1600  # 0.10s windows
    n_win = samples.size // hop
    rms = np.sqrt(np.mean(samples[: n_win * hop].reshape(n_win, hop) ** 2, axis=1) + 1e-10)
    db = 20.0 * np.log10(rms + 1e-10)
    med = float(np.median(db))
    peaks: list[dict[str, float]] = []
    for i in range(1, len(db) - 1):
        if db[i] > med + 6.0 and db[i] >= db[i - 1] and db[i] >= db[i + 1]:
            t = round(i * 0.10, 2)
            if not peaks or t - peaks[-1]["t"] >= 0.35:
                peaks.append({"t": t, "db": round(float(db[i]), 1)})
    return peaks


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


def _write_preview_launcher(proj: Path) -> Path:
    rel_stage = os.path.relpath(STAGE_HTML, proj).replace("\\", "/")
    film_rel = os.path.relpath(proj / "film.js", VIBE_DIR).replace("\\", "/")
    video_rel = os.path.relpath(proj / "input.mp4", VIBE_DIR).replace("\\", "/")
    target = f"{rel_stage}?mode=preview&film={quote(film_rel)}&video={quote(video_rel)}"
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


def cmd_analyze(args: argparse.Namespace) -> None:
    proj = _ensure_project(args.project)
    inp = proj / "input.mp4"
    if args.input:
        src = Path(args.input).resolve()
        if not src.is_file():
            raise FileNotFoundError(f"Input video not found: {src}")
        if src != inp.resolve():
            shutil.copy2(src, inp)
    if not inp.is_file():
        raise FileNotFoundError(f"No input.mp4 in {proj}; pass --input <video.mp4>")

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


def _over_bgra(dst_bgr: np.ndarray, src_bgra: np.ndarray) -> np.ndarray:
    alpha = (src_bgra[..., 3:4].astype(np.float32)) * (1.0 / 255.0)
    out = src_bgra[..., :3].astype(np.float32) * alpha + dst_bgr.astype(np.float32) * (1.0 - alpha)
    return np.clip(out, 0, 255).astype(np.uint8)


def _decode_png_bgra(png_bytes: bytes) -> np.ndarray:
    arr = cv2.imdecode(np.frombuffer(png_bytes, np.uint8), cv2.IMREAD_UNCHANGED)
    if arr is None:
        raise RuntimeError("Failed to decode Chromium screenshot PNG")
    if arr.shape[2] == 3:
        arr = cv2.cvtColor(arr, cv2.COLOR_BGR2BGRA)
    return arr


def _capture_full_bgr(cdp) -> np.ndarray:
    res = cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 96})
    raw = base64.b64decode(res["data"])
    arr = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    if arr is None:
        raise RuntimeError("Failed to decode CDP JPEG screenshot")
    return arr


def _build_subtitle_cache(page, subtitles: list[dict[str, Any]], out_w: int, out_h: int) -> list[dict[str, Any]]:
    """Pre-render each unique browser-styled subtitle pill ONCE (bottom 170px strip)."""
    strip_h = min(170, out_h)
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
    presenter_bgr: np.ndarray,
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
    if pass_mode == "full" and full_bgr is not None:
        comp = full_bgr.copy()
        if sub_cache:
            comp = _overlay_cached_subtitle(comp, t, sub_cache)
        return comp

    cam = plan.get("camera") or {}
    scale = float(cam.get("scale", 1.0))
    tx = float(cam.get("tx", 0.0))
    ty = float(cam.get("ty", 0.0))
    bg_dim = float(plan.get("bgDim", 0.0))

    pres = _apply_camera_and_resize(presenter_bgr, out_w, out_h, scale, tx, ty)
    if pass_mode == "none":
        if sub_cache:
            pres = _overlay_cached_subtitle(pres, t, sub_cache)
        return pres

    # Subtle cinematic background separation ONLY behind the presenter when 3D AR is active
    bg = pres
    if bg_dim > 0.005:
        dim_factor = 1.0 - bg_dim * 0.44
        bg_f = pres.astype(np.float32) * (dim_factor * (1.0 - bg_dim * 0.35 + bg_dim * 0.35 * vignette))
        bg = np.clip(bg_f, 0, 255).astype(np.uint8)

    if pass_mode == "front_only" or matte_gray is None:
        comp = bg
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
    a_fg = (matte_rs.astype(np.float32) * (1.0 / 255.0))[..., None]
    comp_f = pres.astype(np.float32) * a_fg + comp.astype(np.float32) * (1.0 - a_fg)
    comp = np.clip(comp_f, 0, 255).astype(np.uint8)

    if front_bgra is not None:
        comp = _over_bgra(comp, front_bgra)
    if sub_cache:
        comp = _overlay_cached_subtitle(comp, t, sub_cache)
    return comp


def _open_stage_page(pw, proj: Path, out_w: int, out_h: int, *, external_sub: bool = True):
    film_path = proj / "film.js"
    if not film_path.is_file():
        raise FileNotFoundError(f"Missing film script: {film_path}")
    browser = pw.chromium.launch(headless=True, args=_gpu_chrome_args())
    context = browser.new_context(viewport={"width": out_w, "height": out_h}, device_scale_factor=1)
    page = context.new_page()
    cdp = context.new_cdp_session(page)
    errors: list[str] = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)

    film_rel = os.path.relpath(film_path, VIBE_DIR).replace("\\", "/")
    sub_flag = "&nosub=1" if external_sub else ""
    url = f"{_file_uri(STAGE_HTML)}?mode=render&film={quote(film_rel)}{sub_flag}"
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
    elif pm == "front_only":
        page.evaluate("(t) => window.__vibeRender(t, 'front')", float(t))
        front_bgra = _decode_png_bgra(page.screenshot(type="png", omit_background=True))
    elif pm == "back_only":
        page.evaluate("(t) => window.__vibeRender(t, 'back')", float(t))
        back_bgra = _decode_png_bgra(page.screenshot(type="png", omit_background=True))
    elif pm == "sandwich":
        page.evaluate("(t) => window.__vibeRender(t, 'back')", float(t))
        back_bgra = _decode_png_bgra(page.screenshot(type="png", omit_background=True))
        page.evaluate("(t) => window.__vibeRender(t, 'front')", float(t))
        front_bgra = _decode_png_bgra(page.screenshot(type="png", omit_background=True))
    return back_bgra, front_bgra, full_bgr


# -----------------------------------------------------------------------------
# 3. PREVIEW: 5-Second Composited Keyframe Verification Sheet
# -----------------------------------------------------------------------------
def cmd_preview(args: argparse.Namespace) -> None:
    proj = _ensure_project(args.project)
    inp = proj / "input.mp4"
    matte_path = proj / "cache" / "matte.mp4"
    out_w, out_h = args.width, args.height

    cap = cv2.VideoCapture(str(inp))
    src_fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    duration = float(cap.get(cv2.CAP_PROP_FRAME_COUNT)) / src_fps
    mcap = cv2.VideoCapture(str(matte_path)) if matte_path.is_file() else None

    if args.times:
        times = [float(x.strip()) for x in args.times.split(",") if x.strip()]
    else:
        times = [round(duration * (i + 0.5) / 12.0, 2) for i in range(12)]

    stills_dir = proj / "output" / "stills"
    stills_dir.mkdir(parents=True, exist_ok=True)
    vignette = _build_vignette_mask(out_w, out_h)

    t0 = time.perf_counter()
    thumbs: list[tuple[float, np.ndarray]] = []
    with sync_playwright() as pw:
        browser, page, cdp, meta = _open_stage_page(pw, proj, out_w, out_h, external_sub=True)
        try:
            sub_cache = _build_subtitle_cache(page, meta.get("subtitles") or [], out_w, out_h)
            for t in times:
                f_idx = max(0, int(round(t * src_fps)))
                cap.set(cv2.CAP_PROP_POS_FRAMES, f_idx)
                ok, pres_bgr = cap.read()
                if not ok:
                    continue
                matte_gray = None
                if mcap is not None:
                    mcap.set(cv2.CAP_PROP_POS_FRAMES, f_idx)
                    mok, mbgr = mcap.read()
                    if mok:
                        matte_gray = cv2.cvtColor(mbgr, cv2.COLOR_BGR2GRAY)

                plan = page.evaluate("(t) => window.__vibeFramePlan(t)", float(t))
                pm = plan.get("passMode", "sandwich")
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

    cap.release()
    if mcap is not None:
        mcap.release()

    cols = 4
    tw, th = 480, 270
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
    clean = name.replace(".wav", "").strip()
    dirs: list[Path] = []
    if proj is not None:
        dirs.append(proj / "assets" / "sfx")
    dirs.extend([ASSETS_AUDIO_CUSTOM_DIR, ASSETS_AUDIO_V3_DIR])
    for d in dirs:
        p = d / f"{clean}.wav"
        if p.is_file():
            return p
    return None


def _render_audio_master(
    inp: Path,
    duration: float,
    meta: dict[str, Any],
    sfx_cues: list[dict[str, Any]],
    out_wav: Path,
    proj: Path | None = None,
) -> Path:
    n_samples = int(round(duration * SAMPLE_RATE))
    # 1) Denoised & calibrated voice
    voice_mono = extract_mastered_voice(inp, duration=duration)
    if voice_mono.ndim == 2:
        voice_mono = voice_mono.mean(axis=1)
    if voice_mono.shape[0] < n_samples:
        voice_mono = np.pad(voice_mono, (0, n_samples - voice_mono.shape[0]))
    else:
        voice_mono = voice_mono[:n_samples]
    mix = np.stack([voice_mono, voice_mono], axis=1).astype(np.float32)

    # 2) Subtle vocal-ducked BGM (swells gracefully during silent 3D showcase beats!)
    bgm_name = (meta or {}).get("bgm", "bgm_groove_tech")
    if bgm_name and bgm_name != "none":
        bgm_path = ASSETS_AUDIO_V3_DIR / f"{bgm_name}.wav"
        if bgm_path.is_file():
            bgm = _load_wav_stereo(bgm_path)
            if bgm.shape[0] < n_samples:
                reps = math.ceil(n_samples / bgm.shape[0])
                bgm = np.tile(bgm, (reps, 1))
            bgm = bgm[:n_samples]
            env = np.abs(voice_mono)
            win = int(SAMPLE_RATE * 0.25)
            kernel = np.ones(win, dtype=np.float32) / win
            smooth_env = np.convolve(env, kernel, mode="same")
            speaking = np.clip((smooth_env - 0.012) / 0.04, 0.0, 1.0)
            bgm_gain = (0.145 * (1.0 - speaking) + 0.048 * speaking)[:, None]
            fi = min(int(SAMPLE_RATE * 0.6), n_samples)
            fo = min(int(SAMPLE_RATE * 1.0), n_samples)
            bgm_gain[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
            bgm_gain[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]
            mix += bgm * bgm_gain

    # 3) 0ms-accurate real CC0 Foley micro-SFX with optional stereo pan [-1..+1] & pitch rate
    placed = 0
    for cue in sfx_cues or []:
        t_cue = float(cue.get("t", 0.0))
        name = str(cue.get("name", ""))
        vol = float(cue.get("vol", 0.32))
        pan = max(-1.0, min(1.0, float(cue.get("pan", 0.0))))
        rate = float(cue.get("rate", 1.0))
        p = _resolve_sfx_file(name, proj=proj)
        if not p or t_cue < 0 or t_cue >= duration:
            continue
        sfx = _load_wav_stereo(p)
        if abs(rate - 1.0) > 0.01 and sfx.shape[0] > 64:
            n_new = max(64, int(round(sfx.shape[0] / rate)))
            xp = np.linspace(0, 1, sfx.shape[0])
            x = np.linspace(0, 1, n_new)
            sfx = np.stack([np.interp(x, xp, sfx[:, 0]), np.interp(x, xp, sfx[:, 1])], axis=1).astype(np.float32)
        # Equal-power stereo pan so dealt cards snap Left/Right matching screen trajectory!
        ang = (pan + 1.0) * (math.pi * 0.25)
        g_l = math.cos(ang) * 1.4142 * vol
        g_r = math.sin(ang) * 1.4142 * vol
        start_i = int(round(t_cue * SAMPLE_RATE))
        end_i = min(n_samples, start_i + sfx.shape[0])
        if end_i > start_i:
            seg = sfx[: end_i - start_i]
            mix[start_i:end_i, 0] += seg[:, 0] * g_l
            mix[start_i:end_i, 1] += seg[:, 1] * g_r
            placed += 1

    # Soft mastering ceiling (-1.0 dBFS, zero digital clipping)
    peak = float(np.max(np.abs(mix))) if mix.size else 1.0
    if peak > 0.88:
        mix = np.tanh(mix / max(peak, 1.0) * 1.15) * 0.89

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.clip(mix * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())
    print(f"[audio] Mastered voice + {bgm_name} + {placed} sample-accurate SFX -> {out_wav}")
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
) -> dict[str, Any]:
    cap = cv2.VideoCapture(str(inp))
    src_fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    mcap = cv2.VideoCapture(str(matte_path)) if matte_path.is_file() else None

    start_src_idx = max(0, int(math.floor((start_frame / out_fps) * src_fps + 1e-6)))
    if start_src_idx > 0:
        cap.set(cv2.CAP_PROP_POS_FRAMES, start_src_idx)
        if mcap is not None:
            mcap.set(cv2.CAP_PROP_POS_FRAMES, start_src_idx)
    cur_src_idx = start_src_idx - 1
    cur_pres_bgr = None
    cur_matte_gray = None

    # Skip decoding video frames on pure-3D virtual avatar frames ("full") for max speed!
    def get_source_pair(t_sec: float, pm: str) -> tuple[np.ndarray | None, np.ndarray | None]:
        nonlocal cur_src_idx, cur_pres_bgr, cur_matte_gray
        if pm == "full":
            return None, None
        target_idx = max(0, int(math.floor(t_sec * src_fps + 1e-6)))
        while cur_src_idx < target_idx:
            ok, frame = cap.read()
            if not ok:
                break
            cur_pres_bgr = frame
            if mcap is not None:
                mok, mf = mcap.read()
                if mok:
                    cur_matte_gray = cv2.cvtColor(mf, cv2.COLOR_BGR2GRAY)
            cur_src_idx += 1
        return cur_pres_bgr, cur_matte_gray

    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    enc_args = ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "18", "-pix_fmt", "yuv420p"]
    if use_cpu:
        enc_args = ["-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p"]

    ff_proc = subprocess.Popen(
        [
            ffmpeg_bin, "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{out_w}x{out_h}", "-r", f"{out_fps:.6f}",
            "-i", "pipe:0",
            *enc_args,
            str(out_mp4),
        ],
        stdin=subprocess.PIPE,
    )
    vignette = _build_vignette_mask(out_w, out_h)
    t0 = time.perf_counter()
    count = end_frame - start_frame

    with sync_playwright() as pw:
        browser, page, cdp, film_meta = _open_stage_page(pw, proj, out_w, out_h, external_sub=True)
        try:
            sub_cache = _build_subtitle_cache(page, film_meta.get("subtitles") or [], out_w, out_h)
            times = [i / out_fps for i in range(start_frame, end_frame)]
            plans = page.evaluate("(ts) => ts.map(t => window.__vibeFramePlan(t))", times)

            for local_i, t in enumerate(times):
                plan = plans[local_i]
                pm = plan.get("passMode", "sandwich")
                pres_bgr, matte_gray = get_source_pair(t, pm)
                back_bgra, front_bgra, full_bgr = _capture_passes(page, cdp, t, pm)

                comp = _compose_ar_frame(
                    pres_bgr, matte_gray, out_w=out_w, out_h=out_h,
                    plan=plan, vignette=vignette,
                    back_bgra=back_bgra, front_bgra=front_bgra, full_bgr=full_bgr,
                    t=t, sub_cache=sub_cache,
                )
                assert ff_proc.stdin is not None
                ff_proc.stdin.write(comp.tobytes())

                if (local_i + 1) % max(1, int(out_fps * 2)) == 0 or local_i == count - 1:
                    elapsed = time.perf_counter() - t0
                    fps_eff = (local_i + 1) / max(elapsed, 1e-3)
                    prefix = f"[{shard_tag}] " if shard_tag else ""
                    print(f"  {prefix}frame {local_i+1:4d}/{count} (t={t:05.2f}s) | {fps_eff:.1f} fps | {elapsed:.1f}s", flush=True)
        finally:
            browser.close()

    cap.release()
    if mcap is not None:
        mcap.release()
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

    probe = probe_video(inp)
    duration = float(probe["duration"])
    out_fps = float(args.fps)
    out_w, out_h = args.width, args.height
    total_frames = int(round(duration * out_fps))

    # Worker shard mode (invoked internally by parent parallel orchestrator)
    if args.frame_range and args.shard_out:
        s_str, e_str = args.frame_range.split(":")
        meta = _render_frame_shard(
            proj, inp, matte_path, Path(args.shard_out),
            start_frame=int(s_str), end_frame=int(e_str),
            out_fps=out_fps, out_w=out_w, out_h=out_h,
            use_cpu=args.cpu, shard_tag=f"shard {s_str}-{e_str}",
        )
        if args.meta_out:
            Path(args.meta_out).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        return

    t0 = time.perf_counter()
    workers = max(1, min(int(args.workers), 6))
    if total_frames < 120:
        workers = 1
    print(f"[render] Deterministic {out_w}x{out_h} @ {out_fps:.0f}fps ({total_frames} frames, {duration:.2f}s, {workers} workers)")

    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    video_only = out_dir / "_video_silent.mp4"
    film_meta: dict[str, Any] = {}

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

        shard_files: list[Path] = []
        for p, sp in procs:
            rc = p.wait()
            if rc != 0:
                raise RuntimeError(f"Render worker failed (exit {rc}) for {sp}")
            shard_files.append(sp)

        if meta_json.is_file():
            film_meta = json.loads(meta_json.read_text(encoding="utf-8"))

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
    master_wav = out_dir / "master_audio.wav"
    _render_audio_master(inp, duration, film_meta.get("meta") or {}, film_meta.get("sfx") or [], master_wav, proj=proj)

    final_mp4 = out_dir / "final.mp4"
    subprocess.check_call([
        ffmpeg_bin, "-y", "-v", "error",
        "-i", str(video_only), "-i", str(master_wav),
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
        str(final_mp4),
    ])
    video_only.unlink(missing_ok=True)
    _write_preview_launcher(proj)

    dt = time.perf_counter() - t0
    fprobe = probe_video(final_mp4)
    print(
        f"[render] COMPLETE in {dt:.1f}s ({total_frames / max(dt, 1e-3):.1f} eff fps) -> {final_mp4}\n"
        f"         Spec: {fprobe['width']}x{fprobe['height']} @ {fprobe['fps']}fps, {fprobe['duration']:.2f}s"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Vibe Motion — Clean 3D Video Pipeline")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_an = sub.add_parser("analyze", help="Extract Whisper clock, vocal accents, gesture cues & smoothed matte")
    p_an.add_argument("project", help="Project folder (e.g., projects/vibe_demo)")
    p_an.add_argument("--input", help="Source video path to copy into project/input.mp4")
    p_an.add_argument("--force", action="store_true", help="Recompute person matte even if cached")
    p_an.set_defaults(func=cmd_analyze)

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
    p_re.add_argument("--frame-range", default="", help=argparse.SUPPRESS)
    p_re.add_argument("--shard-out", default="", help=argparse.SUPPRESS)
    p_re.add_argument("--meta-out", default="", help=argparse.SUPPRESS)
    p_re.set_defaults(func=cmd_render)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
