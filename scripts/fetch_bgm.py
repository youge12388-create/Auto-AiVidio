"""按 assets/audio/custom/manifest.json 可靠拉取 17 首 CC-BY 3.0 真实多段编曲 BGM，转码为 48kHz 立体声 WAV 并执行频谱/立体声/时长质检。"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any

import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "src"))

from koubo.audio import SAMPLE_RATE, analyze_beat_grid  # noqa: E402
from koubo.config import ASSETS_AUDIO_CUSTOM_DIR, resolve_ffmpeg_binaries  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AutoAiVidio/3.0 (Real BGM Provisioner)"}


def _download_with_retry(url: str, dst: Path, *, timeout: int = 90, tries: int = 3) -> None:
    last_exc: Exception | None = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
            if len(data) < 50_000:
                raise IOError(f"Downloaded payload too small ({len(data)} bytes)")
            part = dst.with_suffix(dst.suffix + ".part")
            part.write_bytes(data)
            part.replace(dst)
            return
        except Exception as exc:
            last_exc = exc
            if attempt < tries - 1:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Failed to download {url} after {tries} attempts: {last_exc}")


def verify_bgm_wav(wav_path: Path, *, min_duration_sec: float = 90.0) -> dict[str, Any]:
    """声学质检 BGM WAV：校验 48kHz 立体声、时长 >=90s、>4kHz 高频空气感（拦截闷糊正弦循环）与立体声宽度。"""
    if not wav_path.is_file():
        return {"ok": False, "errors": [f"Missing file: {wav_path}"]}

    errors: list[str] = []
    with wave.open(str(wav_path), "rb") as wf:
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    dur = n_frames / float(sr) if sr > 0 else 0.0
    if ch != 2:
        errors.append(f"Expected 2 channels, got {ch}")
    if sr != SAMPLE_RATE:
        errors.append(f"Expected {SAMPLE_RATE}Hz, got {sr}Hz")
    if dur < min_duration_sec:
        errors.append(f"Duration {dur:.1f}s < {min_duration_sec:.1f}s")

    arr = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    stereo = arr.reshape((-1, ch))[:, :2] if ch >= 2 else np.column_stack([arr, arr])
    mid = 0.5 * (stereo[:, 0] + stereo[:, 1])
    side = 0.5 * (stereo[:, 0] - stereo[:, 1])
    rms = float(np.sqrt(np.mean(mid * mid)) + 1e-12)
    rms_db = round(20.0 * float(np.log10(rms)), 2)
    stereo_width = round(float(np.sqrt(np.mean(side * side)) / rms), 3)

    # 抽样前 30 秒计算频谱质心与 >4kHz 高频能量占比（闷糊 v3 正弦循环 >4kHz 仅 0.00-0.02%）
    sample_n = min(len(mid), 30 * sr)
    spec = np.abs(np.fft.rfft(mid[:sample_n].astype(np.float64))) ** 2
    freqs = np.fft.rfftfreq(sample_n, 1.0 / sr)
    tot_e = float(np.sum(spec) + 1e-12)
    hi_4k_ratio = float(np.sum(spec[freqs >= 4000.0]) / tot_e)
    centroid_hz = float(np.sum(freqs * np.sqrt(spec)) / (np.sum(np.sqrt(spec)) + 1e-12))

    if hi_4k_ratio < 0.002 and centroid_hz < 450.0:
        errors.append(f"Spectrum too muffled (centroid={centroid_hz:.0f}Hz, >4kHz={hi_4k_ratio:.4%})")

    bg = analyze_beat_grid(stereo[: min(len(stereo), 45 * sr)], sr=sr)
    sha256 = hashlib.sha256(wav_path.read_bytes()).hexdigest()[:16]

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "duration_sec": round(dur, 2),
        "rms_db": rms_db,
        "centroid_hz": round(centroid_hz, 1),
        "high_4k_ratio": round(hi_4k_ratio, 5),
        "stereo_width": stereo_width,
        "bpm": bg.get("bpm"),
        "size_bytes": wav_path.stat().st_size,
        "sha256_16": sha256,
    }


def provision_bgm(
    *,
    manifest_path: Path | None = None,
    custom_dir: Path = ASSETS_AUDIO_CUSTOM_DIR,
    slots: list[str] | None = None,
    clip_sec: int = 120,
    force: bool = False,
    verify_only: bool = False,
) -> dict[str, Any]:
    """拉取并验证 manifest.json 中全部真实 BGM 曲目，回写实测声学指标。"""
    mpath = manifest_path or (custom_dir / "manifest.json")
    if not mpath.is_file():
        raise FileNotFoundError(f"找不到 BGM 清单文件: {mpath}")

    items: list[dict[str, Any]] = json.loads(mpath.read_text(encoding="utf-8"))
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    custom_dir.mkdir(parents=True, exist_ok=True)
    target_slots = set(slots) if slots else None

    results: list[dict[str, Any]] = []
    failed = 0

    with tempfile.TemporaryDirectory(prefix="koubo_bgm_") as tmp:
        tmp_dir = Path(tmp)
        for item in items:
            slot = str(item["slot"])
            if target_slots and slot not in target_slots:
                continue
            out_wav = custom_dir / item["file"]
            min_dur = float(item.get("min_duration_sec", 90.0))

            if verify_only:
                v = verify_bgm_wav(out_wav, min_duration_sec=min_dur)
                status = "OK" if v["ok"] else "FAIL"
                if not v["ok"]:
                    failed += 1
                print(
                    f"[{status:4s}] {out_wav.name:26s} dur={v.get('duration_sec', 0):6.1f}s "
                    f"cent={v.get('centroid_hz', 0):6.0f}Hz >4k={v.get('high_4k_ratio', 0):.3%} "
                    f"s/m={v.get('stereo_width', 0):.3f} bpm={v.get('bpm')} err={v.get('errors')}"
                )
                results.append({"slot": slot, "file": str(out_wav), **v})
                continue

            need_fetch = force or not out_wav.is_file() or out_wav.stat().st_size < 1_000_000
            if not need_fetch:
                v_exist = verify_bgm_wav(out_wav, min_duration_sec=min_dur)
                if v_exist["ok"]:
                    print(f"[SKIP] 已通过质检: {out_wav.name} ({item.get('title')}, {v_exist['duration_sec']}s, {v_exist['bpm']} BPM)")
                    item.update({
                        "duration_sec": v_exist["duration_sec"],
                        "bpm": v_exist["bpm"],
                        "centroid_hz": v_exist["centroid_hz"],
                        "high_4k_ratio": v_exist["high_4k_ratio"],
                        "stereo_width": v_exist["stereo_width"],
                        "size_bytes": v_exist["size_bytes"],
                        "sha256_16": v_exist["sha256_16"],
                    })
                    results.append({"slot": slot, "file": str(out_wav), **v_exist})
                    continue
                print(f"[REDO] 现有文件未通过质检 ({v_exist['errors']})，重新拉取: {out_wav.name}")

            url = item["source_url"]
            print(f"[GET ] {out_wav.name} <- {item.get('title')} ({item.get('license')})")
            raw_mp3 = tmp_dir / f"{slot}.mp3"
            tmp_wav = tmp_dir / f"{slot}.wav"
            try:
                _download_with_retry(url, raw_mp3)
                cmd = [
                    ffmpeg_bin,
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(raw_mp3),
                    "-t",
                    str(clip_sec),
                    "-ac",
                    "2",
                    "-ar",
                    str(SAMPLE_RATE),
                    "-c:a",
                    "pcm_s16le",
                    str(tmp_wav),
                ]
                subprocess.run(cmd, check=True)
                v = verify_bgm_wav(tmp_wav, min_duration_sec=min_dur)
                if not v["ok"]:
                    raise RuntimeError(f"Acoustic verification failed: {v['errors']}")
                part_out = out_wav.with_suffix(".wav.part")
                part_out.write_bytes(tmp_wav.read_bytes())
                part_out.replace(out_wav)
                item.update({
                    "duration_sec": v["duration_sec"],
                    "bpm": v["bpm"],
                    "centroid_hz": v["centroid_hz"],
                    "high_4k_ratio": v["high_4k_ratio"],
                    "stereo_width": v["stereo_width"],
                    "size_bytes": out_wav.stat().st_size,
                    "sha256_16": v["sha256_16"],
                })
                print(
                    f"[OK  ] {out_wav.name:26s} {v['duration_sec']:6.1f}s | {v['bpm']} BPM | "
                    f"cent={v['centroid_hz']:.0f}Hz | >4k={v['high_4k_ratio']:.3%} | s/m={v['stereo_width']:.3f}"
                )
                results.append({"slot": slot, "file": str(out_wav), **v})
            except Exception as exc:
                failed += 1
                print(f"[FAIL] {out_wav.name}: {exc}", file=sys.stderr)
                results.append({"slot": slot, "file": str(out_wav), "ok": False, "errors": [str(exc)]})

    if not verify_only:
        mpath.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {"total": len(results), "passed": len(results) - failed, "failed": failed, "items": results}


def main() -> None:
    parser = argparse.ArgumentParser(description="Provision & verify real CC-BY 3.0 BGM tracks into assets/audio/custom/")
    parser.add_argument("--slots", default="", help="Comma-separated slot names to fetch (default: all)")
    parser.add_argument("--duration", type=int, default=120, help="Target clip duration in seconds (90-180, default 120)")
    parser.add_argument("--force", action="store_true", help="Re-download even if valid WAV exists")
    parser.add_argument("--verify-only", action="store_true", help="Only verify existing WAV files without downloading")
    args = parser.parse_args()

    slot_list = [s.strip() for s in args.slots.split(",") if s.strip()] or None
    rep = provision_bgm(
        slots=slot_list,
        clip_sec=max(90, min(180, int(args.duration))),
        force=args.force,
        verify_only=args.verify_only,
    )
    print(f"BGM 质检汇总: {rep['passed']}/{rep['total']} 通过 (failed={rep['failed']})")
    if rep["failed"] > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
