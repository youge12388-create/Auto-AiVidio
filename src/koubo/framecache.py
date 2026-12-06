"""舞台内嵌视频取帧缓存通道（契约 X4，供 graphics.py 与 vibe.py 共用）。

将 3D 卡片背面、轴测叠层板、贴片墙或 VibeKit 3D 画框内嵌的视频预抽为定帧率 JPEG 序列，
使 Playwright / WebGL 60fps 锁帧渲染时无需依赖浏览器实时解码 `<video>`。
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image

from .config import DEFAULT_FPS, ROOT_DIR, resolve_ffmpeg_binaries

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
_STAGE_VIDEO_KEYS = {"media", "src", "video"}


def _is_video_ref(raw: str) -> bool:
    s = raw.strip()
    if not s or s.startswith(("http://", "https://", "data:", "blob:")):
        return False
    return Path(s).suffix.lower() in VIDEO_EXTS


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _cache_key(src_path: Path, trim_start: float, max_sec: float | None) -> str:
    base_sha = _file_sha256(src_path)
    ts = max(0.0, float(trim_start or 0.0))
    ms = float(max_sec) if (max_sec is not None and float(max_sec) > 0.0) else None
    if ts <= 1e-4 and ms is None:
        return base_sha[:16]
    tag = f"{base_sha}|trim={ts:.3f}|max={ms:.3f}" if ms is not None else f"{base_sha}|trim={ts:.3f}"
    return hashlib.sha256(tag.encode("utf-8")).hexdigest()[:16]


def extract_video_frames(
    src: str | Path,
    fps: int = DEFAULT_FPS,
    max_w: int = 960,
    trim_start: float = 0.0,
    max_sec: float | None = None,
    cache_root: Path | None = None,
) -> dict[str, Any]:
    """抽取视频为定帧率 JPEG 序列并缓存，返回契约 X4 字典。

    缓存目录：`cache/stage_video/<sha256[:16]>_<fps>_<max_w>/`
    文件名：`frame_00001.jpg` .. `frame_{count:05d}.jpg`（1-indexed）
    返回：`{"dir": Path, "pattern": "frame_%05d.jpg", "fps": int, "count": int, "w": int, "h": int}`
    """
    src_path = Path(src).resolve()
    if not src_path.is_file():
        raise FileNotFoundError(f"stage_video 源视频不存在: {src_path}")

    fps_i = max(1, int(round(float(fps))))
    max_w_i = max(64, int(round(float(max_w))))
    trim_s = max(0.0, float(trim_start or 0.0))
    max_s = float(max_sec) if (max_sec is not None and float(max_sec) > 0.0) else None

    root = Path(cache_root).resolve() if cache_root is not None else (ROOT_DIR / "cache" / "stage_video")
    key = _cache_key(src_path, trim_s, max_s)
    out_dir = root / f"{key}_{fps_i}_{max_w_i}"
    meta_path = out_dir / "meta.json"
    pattern = "frame_%05d.jpg"

    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            cnt = int(meta.get("count", 0))
            if (
                cnt > 0
                and int(meta.get("fps", 0)) == fps_i
                and (out_dir / "frame_00001.jpg").is_file()
                and (out_dir / f"frame_{cnt:05d}.jpg").is_file()
            ):
                return {
                    "dir": out_dir,
                    "pattern": pattern,
                    "fps": fps_i,
                    "count": cnt,
                    "w": int(meta["w"]),
                    "h": int(meta["h"]),
                }
        except Exception:
            pass

    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in out_dir.glob("frame_*.jpg"):
        try:
            stale.unlink()
        except OSError:
            pass

    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    # 仅缩小不放大，保证输出高度为偶数
    vf = f"fps={fps_i},scale=w='min(iw,{max_w_i})':h=-2:flags=lanczos"
    cmd: list[str] = [ffmpeg_bin, "-y", "-hide_banner", "-v", "error"]
    if trim_s > 1e-4:
        cmd += ["-ss", f"{trim_s:.3f}"]
    cmd += ["-i", str(src_path)]
    if max_s is not None:
        cmd += ["-t", f"{max_s:.3f}"]
    cmd += [
        "-an",
        "-vf",
        vf,
        "-q:v",
        "3",
        "-start_number",
        "1",
        str(out_dir / pattern),
    ]
    subprocess.run(cmd, check=True)

    frames = sorted(out_dir.glob("frame_*.jpg"))
    if not frames:
        raise RuntimeError(f"stage_video 抽帧失败（未产生帧文件）: {src_path}")

    with Image.open(frames[0]) as im:
        w, h = im.size

    info = {
        "pattern": pattern,
        "fps": fps_i,
        "count": len(frames),
        "w": int(w),
        "h": int(h),
        "src": str(src_path),
        "trim_start": trim_s,
        "max_sec": max_s,
    }
    tmp_meta = out_dir / "meta.json.tmp"
    tmp_meta.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_meta.replace(meta_path)

    return {
        "dir": out_dir,
        "pattern": pattern,
        "fps": fps_i,
        "count": len(frames),
        "w": int(w),
        "h": int(h),
    }


def frame_uri_pattern(cache_info: dict[str, Any]) -> str:
    """将 extract_video_frames 返回的缓存信息转换为浏览器可加载的 file:// URI 模板。"""
    base_uri = Path(cache_info["dir"]).resolve().as_uri().rstrip("/")
    return f"{base_uri}/{cache_info['pattern']}"


def _walk_video_refs(obj: Any, out: set[str]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in _STAGE_VIDEO_KEYS and isinstance(v, str) and _is_video_ref(v):
                out.add(v.strip())
            elif isinstance(v, (dict, list)):
                _walk_video_refs(v, out)
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, (dict, list)):
                _walk_video_refs(item, out)


def collect_stage_video_refs(
    storyboard: dict[str, Any],
) -> tuple[list[str], list[tuple[float, float]]]:
    """扫描 storyboard.scenes[].data 中引用的舞台内嵌视频及其所在镜头时间区间。"""
    ordered_refs: list[str] = []
    seen: set[str] = set()
    intervals: list[tuple[float, float]] = []

    for sc in storyboard.get("scenes") or []:
        data = sc.get("data")
        if not isinstance(data, dict):
            continue
        found: set[str] = set()
        _walk_video_refs(data, found)
        if found:
            st = float(sc.get("start", 0.0))
            ed = float(sc.get("end", st))
            if ed > st:
                intervals.append((st, ed))
            for ref in sorted(found):
                if ref not in seen:
                    seen.add(ref)
                    ordered_refs.append(ref)

    return ordered_refs, intervals
