"""使用 ffprobe 获取视频基础元数据。"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from .config import resolve_ffmpeg_binaries


def _parse_rate(rate_str: str) -> float:
    if not rate_str or rate_str == "0/0":
        return 0.0
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        den_f = float(den)
        return float(num) / den_f if den_f else 0.0
    return float(rate_str)


def probe_video(video_path: str | Path) -> dict[str, Any]:
    """探测视频时长、分辨率、帧率与音视频流信息。"""
    _, ffprobe_bin = resolve_ffmpeg_binaries()
    path = Path(video_path)
    if not path.is_file():
        raise FileNotFoundError(f"视频文件不存在: {path}")

    cmd = [
        ffprobe_bin,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=True)
    data = json.loads(res.stdout)

    streams = data.get("streams", [])
    fmt = data.get("format", {})

    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if v_stream is None:
        raise ValueError(f"未在文件中检测到视频流: {path}")

    width = int(v_stream["width"])
    height = int(v_stream["height"])

    # 处理手机拍摄常见的旋转元信息，确保宽高与视觉方向一致
    rotation = 0
    tags = v_stream.get("tags") or {}
    if "rotate" in tags:
        try:
            rotation = int(tags["rotate"])
        except ValueError:
            rotation = 0
    for side in v_stream.get("side_data_list") or []:
        if "rotation" in side:
            try:
                rotation = int(side["rotation"])
            except ValueError:
                pass
    if abs(rotation) in (90, 270):
        width, height = height, width

    fps = _parse_rate(v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate") or "30/1")
    duration = float(fmt.get("duration") or v_stream.get("duration") or 0.0)
    nb_frames_raw = v_stream.get("nb_frames")
    nb_frames = int(nb_frames_raw) if nb_frames_raw and str(nb_frames_raw).isdigit() else None
    pix_fmt = str(v_stream.get("pix_fmt") or "").strip().lower()
    has_alpha = bool(
        pix_fmt.startswith(("yuva", "rgba", "bgra", "argb", "abgr", "gbrap", "ya8", "ya16", "ayuv"))
        or (v_stream.get("tags") or {}).get("alpha_mode") == "1"
    )

    return {
        "path": str(path),
        "duration": round(duration, 4),
        "width": width,
        "height": height,
        "fps": round(fps, 3),
        "rotation": rotation,
        "has_audio": a_stream is not None,
        "video_codec": v_stream.get("codec_name"),
        "audio_codec": a_stream.get("codec_name") if a_stream else None,
        "pix_fmt": pix_fmt or None,
        "has_alpha": has_alpha,
        "nb_frames": nb_frames,
    }
