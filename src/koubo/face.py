"""基于 OpenCV YuNet（及无模型兜底算法）的多帧主讲人人脸构图自动定位模块。"""

from __future__ import annotations

import concurrent.futures
import json
import subprocess
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .config import ASSETS_DIR, resolve_ffmpeg_binaries
from .probe import probe_video

YUNET_MODEL_PATH = ASSETS_DIR / "models" / "face_detection_yunet_2023mar.onnx"


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v


def _detect_face_yunet(img_bgr: np.ndarray, model_path: Path) -> dict[str, float] | None:
    """使用 OpenCV 原生 FaceDetectorYN (YuNet) 检测最大主讲人人脸。"""
    if not hasattr(cv2, "FaceDetectorYN") or not model_path.is_file():
        return None
    h, w = img_bgr.shape[:2]
    if w < 32 or h < 32:
        return None
    # 缩放至长边 <= 640 以加速检测并保持高精度
    scale = min(1.0, 640.0 / max(w, h))
    rw = max(32, int(round(w * scale)))
    rh = max(32, int(round(h * scale)))
    resized = cv2.resize(img_bgr, (rw, rh), interpolation=cv2.INTER_AREA) if scale < 1.0 else img_bgr

    try:
        cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
    except Exception:
        pass
    detector = cv2.FaceDetectorYN.create(
        str(model_path),
        "",
        (rw, rh),
        score_threshold=0.55,
        nms_threshold=0.3,
        top_k=10,
    )
    _, faces = detector.detect(resized)
    if faces is None or len(faces) == 0:
        return None

    # 优先选面积与置信度综合最高的主讲人面部
    best = None
    best_score = -1.0
    for row in faces:
        fx, fy, fw, fh = float(row[0]), float(row[1]), float(row[2]), float(row[3])
        conf = float(row[14]) if len(row) > 14 else 0.7
        if fw <= 4 or fh <= 4:
            continue
        area_frac = (fw * fh) / float(rw * rh)
        # 居中与上半身略加权，避免背景小脸干扰
        cx_n = (fx + fw * 0.5) / rw
        cy_n = (fy + fh * 0.5) / rh
        center_bonus = 1.0 - 0.35 * abs(cx_n - 0.5)
        rank = (area_frac ** 0.65) * conf * center_bonus
        if rank > best_score:
            best_score = rank
            best = (fx / rw, fy / rh, fw / rw, fh / rh, conf)

    if best is None:
        return None

    nx, ny, nw, nh, conf = best
    # 圆框/主讲舱需要包住头顶到肩颈，中心略下移 4% 脸高，框尺寸取约 1.95× 脸高
    cx = _clamp(nx + nw * 0.5, 0.12, 0.88)
    cy = _clamp(ny + nh * 0.54, 0.14, 0.80)
    size = _clamp(nh * 1.95, 0.34, 0.72)
    return {
        "cx": round(cx, 3),
        "cy": round(cy, 3),
        "size": round(size, 3),
        "bbox": [round(nx, 4), round(ny, 4), round(nw, 4), round(nh, 4)],
        "confidence": round(conf, 3),
    }


def _detect_face_skin_fallback(img_bgr: np.ndarray) -> dict[str, float] | None:
    """无模型文件时的零依赖兜底：YCrCb 肤色聚簇 + 上半身几何先验。"""
    h, w = img_bgr.shape[:2]
    if w < 32 or h < 32:
        return None
    scale = min(1.0, 480.0 / max(w, h))
    rw = max(32, int(round(w * scale)))
    rh = max(32, int(round(h * scale)))
    small = cv2.resize(img_bgr, (rw, rh), interpolation=cv2.INTER_AREA)

    ycrcb = cv2.cvtColor(small, cv2.COLOR_BGR2YCrCb)
    mask = cv2.inRange(ycrcb, np.array([45, 133, 77], dtype=np.uint8), np.array([245, 173, 127], dtype=np.uint8))
    # 排除最底部 22%（通常是手臂/桌面/字幕区）
    mask[int(rh * 0.78) :, :] = 0
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    num_labels, _, stats, centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
    best = None
    best_rank = -1.0
    for i in range(1, num_labels):
        area = int(stats[i, cv2.CC_STAT_AREA])
        area_frac = area / float(rw * rh)
        if area_frac < 0.008 or area_frac > 0.35:
            continue
        bx = float(stats[i, cv2.CC_STAT_LEFT])
        by = float(stats[i, cv2.CC_STAT_TOP])
        bw = float(stats[i, cv2.CC_STAT_WIDTH])
        bh = float(stats[i, cv2.CC_STAT_HEIGHT])
        aspect = bw / max(1.0, bh)
        if aspect < 0.45 or aspect > 1.75:
            continue
        cx_n = float(centroids[i][0]) / rw
        cy_n = float(centroids[i][1]) / rh
        # 倾向画面上部居中区域
        pos_w = (1.0 - 0.4 * abs(cx_n - 0.5)) * (1.0 - 0.5 * abs(cy_n - 0.35))
        rank = area_frac * max(0.2, pos_w)
        if rank > best_rank:
            best_rank = rank
            best = (bx / rw, by / rh, bw / rw, bh / rh)

    if best is None:
        return None
    nx, ny, nw, nh = best
    return {
        "cx": round(_clamp(nx + nw * 0.5, 0.15, 0.85), 3),
        "cy": round(_clamp(ny + nh * 0.52, 0.16, 0.75), 3),
        "size": round(_clamp(nh * 2.0, 0.36, 0.72), 3),
        "bbox": [round(nx, 4), round(ny, 4), round(nw, 4), round(nh, 4)],
        "confidence": 0.45,
    }


def detect_face_in_image(
    img_bgr: np.ndarray,
    model_path: Path = YUNET_MODEL_PATH,
) -> tuple[dict[str, float] | None, str]:
    """检测单帧图像主讲人人脸，返回 (face_info, method)。"""
    res = _detect_face_yunet(img_bgr, model_path=model_path)
    if res is not None:
        return res, "yunet"
    fb = _detect_face_skin_fallback(img_bgr)
    if fb is not None:
        return fb, "skin_fallback"
    return None, "default"


def _sample_video_frames(video_path: Path, sample_ratios: tuple[float, ...]) -> list[tuple[float, np.ndarray]]:
    """通过 FFmpeg 在视频的多个比例时间点并行抽取帧图像。"""
    info = probe_video(video_path)
    duration = float(info.get("duration") or 0.0)
    if duration <= 0.05:
        return []
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()

    def _grab_one(ratio: float) -> tuple[float, np.ndarray] | None:
        t = _clamp(duration * ratio, 0.05, max(0.05, duration - 0.05))
        cmd = [
            ffmpeg_bin,
            "-v",
            "error",
            "-ss",
            f"{t:.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-f",
            "image2pipe",
            "-vcodec",
            "mjpeg",
            "-",
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, check=True, timeout=12)
            arr = np.frombuffer(res.stdout, dtype=np.uint8)
            img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if img is not None:
                return (round(t, 2), img)
        except Exception:
            return None
        return None

    if len(sample_ratios) <= 1:
        hit = _grab_one(sample_ratios[0]) if sample_ratios else None
        return [hit] if hit is not None else []

    frames: list[tuple[float, np.ndarray]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(5, len(sample_ratios))) as pool:
        for res in pool.map(_grab_one, sample_ratios):
            if res is not None:
                frames.append(res)
    return frames


def detect_video_face(
    video_path: str | Path,
    out_json: str | Path | None = None,
    sample_ratios: tuple[float, ...] = (0.15, 0.32, 0.50, 0.68, 0.84),
    model_path: Path = YUNET_MODEL_PATH,
) -> dict[str, Any]:
    """多帧采样检测视频主讲人人脸中心与头肩占比，取中位数抗单帧遮挡/抖动。"""
    v_path = Path(video_path)
    sampled = _sample_video_frames(v_path, sample_ratios)
    hits: list[dict[str, Any]] = []
    methods: set[str] = set()

    for t_sec, img in sampled:
        det, method = detect_face_in_image(img, model_path=model_path)
        if det is not None:
            methods.add(method)
            hits.append({"t": t_sec, "method": method, **det})

    if hits:
        # 若同时有 yunet 和 fallback，仅汇总高精度 yunet 命中
        yunet_hits = [h for h in hits if h["method"] == "yunet"]
        use_hits = yunet_hits if yunet_hits else hits
        cx = round(float(np.median([h["cx"] for h in use_hits])), 3)
        cy = round(float(np.median([h["cy"] for h in use_hits])), 3)
        size = round(float(np.median([h["size"] for h in use_hits])), 3)
        avg_conf = round(float(np.mean([h["confidence"] for h in use_hits])), 3)
        method_used = "yunet" if yunet_hits else "skin_fallback"
        detected = True
    else:
        cx, cy, size = 0.5, 0.4, 0.55
        avg_conf = 0.0
        method_used = "default"
        detected = False

    payload: dict[str, Any] = {
        "detected": detected,
        "method": method_used,
        "face": {"cx": cx, "cy": cy, "size": size},
        "confidence": avg_conf,
        "sampled_frames": len(sampled),
        "hit_frames": len(hits),
        "samples": hits,
    }
    if out_json is not None:
        out_p = Path(out_json)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def load_project_face(proj: Path, storyboard: dict[str, Any]) -> dict[str, Any]:
    """按优先级解析项目人脸构图参数：storyboard.meta.face > face_detect.json > 默认值。"""
    meta_face = (storyboard.get("meta") or {}).get("face")
    if isinstance(meta_face, dict) and any(k in meta_face for k in ("cx", "cy", "size")):
        return {
            "cx": float(meta_face.get("cx", 0.5)),
            "cy": float(meta_face.get("cy", 0.4)),
            "size": float(meta_face.get("size", 0.55)),
        }
    detect_file = proj / "face_detect.json"
    if detect_file.is_file():
        try:
            data = json.loads(detect_file.read_text(encoding="utf-8"))
            f = data.get("face")
            if isinstance(f, dict):
                return {
                    "cx": float(f.get("cx", 0.5)),
                    "cy": float(f.get("cy", 0.4)),
                    "size": float(f.get("size", 0.55)),
                }
        except Exception:
            pass
    return {"cx": 0.5, "cy": 0.4, "size": 0.55}
