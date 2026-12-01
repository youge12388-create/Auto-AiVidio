"""静音检测与自动切除模块。"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .config import resolve_ffmpeg_binaries
from .probe import probe_video

_SILENCE_START_RE = re.compile(r"silence_start:\s*([0-9.]+)")
_SILENCE_END_RE = re.compile(r"silence_end:\s*([0-9.]+)")


def detect_silences(
    input_path: Path,
    noise_db: str = "-35dB",
    min_silence_dur: float = 0.5,
) -> list[tuple[float, float]]:
    """调用 ffmpeg silencedetect 获取静音区间列表 [(start, end), ...]。"""
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    info = probe_video(input_path)
    duration = info["duration"]
    if not info["has_audio"]:
        return []

    cmd = [
        ffmpeg_bin,
        "-hide_banner",
        "-i",
        str(input_path),
        "-af",
        f"silencedetect=noise={noise_db}:d={min_silence_dur}",
        "-f",
        "null",
        "-",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=True)
    stderr = res.stderr

    silences: list[tuple[float, float]] = []
    cur_start: float | None = None
    for line in stderr.splitlines():
        m_start = _SILENCE_START_RE.search(line)
        if m_start:
            cur_start = float(m_start.group(1))
            continue
        m_end = _SILENCE_END_RE.search(line)
        if m_end and cur_start is not None:
            end = float(m_end.group(1))
            if end > cur_start:
                silences.append((cur_start, end))
            cur_start = None
    if cur_start is not None and duration > cur_start:
        silences.append((cur_start, duration))
    return silences


def compute_keep_intervals(
    duration: float,
    silences: list[tuple[float, float]],
    pad: float = 0.12,
    min_keep_dur: float = 0.15,
) -> list[tuple[float, float]]:
    """根据静音区间反推保留的有声区间，前后各留 pad 秒余量并合并重叠段。"""
    if not silences:
        return [(0.0, duration)]

    raw_keeps: list[tuple[float, float]] = []
    cursor = 0.0
    for s_start, s_end in silences:
        if s_start > cursor:
            raw_keeps.append((cursor, s_start))
        cursor = max(cursor, s_end)
    if cursor < duration:
        raw_keeps.append((cursor, duration))

    if not raw_keeps:
        return []

    padded: list[tuple[float, float]] = []
    for k_start, k_end in raw_keeps:
        if (k_end - k_start) < min_keep_dur:
            continue
        a = max(0.0, k_start - pad)
        b = min(duration, k_end + pad)
        if padded and a <= padded[-1][1] + 0.05:
            padded[-1] = (padded[-1][0], max(padded[-1][1], b))
        else:
            padded.append((a, b))

    return [(round(a, 3), round(b, 3)) for a, b in padded]


def cut_silences(
    input_path: str | Path,
    output_path: str | Path,
    noise_db: str = "-35dB",
    min_silence_dur: float = 0.5,
    pad: float = 0.12,
    no_cut: bool = False,
) -> dict[str, Any]:
    """切除长静音片段并拼接输出 cut.mp4。"""
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    in_path = Path(input_path)
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    info = probe_video(in_path)
    duration = info["duration"]

    if no_cut or not info["has_audio"]:
        shutil.copy2(in_path, out_path)
        return {
            "skipped": True,
            "original_duration": duration,
            "cut_duration": duration,
            "silences": [],
            "keep_intervals": [(0.0, duration)],
        }

    silences = detect_silences(in_path, noise_db=noise_db, min_silence_dur=min_silence_dur)
    keeps = compute_keep_intervals(duration, silences, pad=pad)

    if not keeps:
        raise RuntimeError("静音检测后未留下任何有效语音段，请检查原片音量或使用 --no-cut。")

    # 若基本无需裁剪（仅 1 段且覆盖 98% 以上），直接复制即可
    if len(keeps) == 1 and keeps[0][0] <= 0.05 and (duration - keeps[0][1]) <= 0.05:
        shutil.copy2(in_path, out_path)
        return {
            "skipped": True,
            "reason": "no_significant_silence",
            "original_duration": duration,
            "cut_duration": duration,
            "silences": silences,
            "keep_intervals": keeps,
        }

    filter_lines: list[str] = []
    concat_inputs: list[str] = []
    for idx, (start, end) in enumerate(keeps):
        filter_lines.append(
            f"[0:v]trim=start={start:.3f}:end={end:.3f},setpts=PTS-STARTPTS[v{idx}];"
        )
        filter_lines.append(
            f"[0:a]atrim=start={start:.3f}:end={end:.3f},asetpts=PTS-STARTPTS[a{idx}];"
        )
        concat_inputs.append(f"[v{idx}][a{idx}]")

    n = len(keeps)
    filter_lines.append(f"{''.join(concat_inputs)}concat=n={n}:v=1:a=1[outv][outa]")
    filter_str = "".join(filter_lines)
    filter_script = out_path.with_suffix(".filter.txt")
    filter_script.write_text("\n".join(filter_lines), encoding="utf-8")

    log_path = out_path.with_suffix(".ffmpeg.log")
    filter_arg = (
        ["-/filter_complex", str(filter_script)]
        if len(filter_str) > 16000
        else ["-filter_complex", filter_str]
    )
    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(in_path),
        *filter_arg,
        "-map",
        "[outv]",
        "-map",
        "[outa]",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        str(out_path),
    ]
    with open(log_path, "w", encoding="utf-8") as log_f:
        res = subprocess.run(cmd, stdout=log_f, stderr=subprocess.STDOUT, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"静音剪辑失败，详见日志: {log_path}")

    cut_info = probe_video(out_path)
    return {
        "skipped": False,
        "original_duration": duration,
        "cut_duration": cut_info["duration"],
        "silences": silences,
        "keep_intervals": keeps,
    }
