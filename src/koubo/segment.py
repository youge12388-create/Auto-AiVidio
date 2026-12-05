"""轻量级人像前景分割模块（基于 MediaPipe Selfie Segmentation ONNX，用于 3D AR 深度夹层遮挡合成）。"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .config import SELFIE_SEG_MODEL_PATH

_SESSION_LOCK = threading.Lock()
_ONNX_SESSION: Any = None
_ONNX_INPUT_NAME: str = "pixel_values"
_ONNX_LOAD_FAILED = False


def _get_onnx_session(model_path: Path | None = None) -> tuple[Any, str] | tuple[None, str]:
    """线程安全地懒加载 Selfie Segmentation ONNX 推理会话。"""
    global _ONNX_SESSION, _ONNX_INPUT_NAME, _ONNX_LOAD_FAILED
    target = Path(model_path) if model_path is not None else SELFIE_SEG_MODEL_PATH
    if model_path is None and _ONNX_SESSION is not None:
        return _ONNX_SESSION, _ONNX_INPUT_NAME
    if model_path is None and _ONNX_LOAD_FAILED:
        return None, _ONNX_INPUT_NAME

    with _SESSION_LOCK:
        if model_path is None and _ONNX_SESSION is not None:
            return _ONNX_SESSION, _ONNX_INPUT_NAME
        if not target.is_file():
            if model_path is None:
                _ONNX_LOAD_FAILED = True
            return None, _ONNX_INPUT_NAME
        try:
            import onnxruntime as ort

            sess = ort.InferenceSession(str(target), providers=["CPUExecutionProvider"])
            in_name = sess.get_inputs()[0].name
            if model_path is None:
                _ONNX_SESSION = sess
                _ONNX_INPUT_NAME = in_name
            return sess, in_name
        except Exception:
            if model_path is None:
                _ONNX_LOAD_FAILED = True
            return None, _ONNX_INPUT_NAME


def _fallback_face_torso_alpha(
    width: int,
    height: int,
    face: dict[str, Any] | None = None,
) -> np.ndarray:
    """无模型文件或离线异常时，按人脸坐标生成头肩+躯干双椭圆柔和掩码，保证合成管线稳定。"""
    f = face or {"cx": 0.5, "cy": 0.36, "size": 0.38}
    cx = float(f.get("cx", 0.5)) * width
    cy = float(f.get("cy", 0.36)) * height
    face_sz = max(0.18, min(0.85, float(f.get("size", 0.38))))

    mask = np.zeros((height, width), dtype=np.float32)
    head_rx = max(24, int(round(height * face_sz * 0.24)))
    head_ry = max(32, int(round(height * face_sz * 0.32)))
    cv2.ellipse(
        mask,
        (int(round(cx)), int(round(cy))),
        (head_rx, head_ry),
        0,
        0,
        360,
        1.0,
        -1,
    )
    torso_rx = max(48, int(round(height * face_sz * 0.62)))
    torso_ry = max(80, int(round(height * face_sz * 0.85)))
    torso_cy = int(round(cy + head_ry * 1.95))
    cv2.ellipse(
        mask,
        (int(round(cx)), torso_cy),
        (torso_rx, torso_ry),
        0,
        0,
        360,
        1.0,
        -1,
    )
    k = max(15, (min(width, height) // 36) | 1)
    mask = cv2.GaussianBlur(mask, (k, k), 0)
    return np.clip(mask, 0.0, 1.0)[..., None].astype(np.float32)


class PersonSegmenter:
    """输出与目标画面同分辨率的 `float32 (H, W, 1)` 人像软掩码，用于 AR 深度夹层合成。"""

    def __init__(self, model_path: str | Path | None = None) -> None:
        self.model_path = Path(model_path) if model_path is not None else None

    def segment_person_alpha(
        self,
        frame_bgr: np.ndarray,
        face: dict[str, Any] | None = None,
    ) -> np.ndarray:
        if frame_bgr is None or frame_bgr.size == 0:
            raise ValueError("输入帧为空，无法执行人像前景分割。")
        h, w = frame_bgr.shape[:2]
        sess, in_name = _get_onnx_session(self.model_path)
        if sess is None:
            return _fallback_face_torso_alpha(w, h, face=face)

        try:
            small_bgr = cv2.resize(frame_bgr, (256, 256), interpolation=cv2.INTER_AREA)
            rgb = cv2.cvtColor(small_bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
            in_shape = sess.get_inputs()[0].shape
            if len(in_shape) == 4 and in_shape[-1] == 3:
                inp = rgb[None, ...]
            else:
                inp = np.transpose(rgb, (2, 0, 1))[None, ...]
            raw = sess.run(None, {in_name: inp})[0]
            alpha_256 = np.squeeze(raw).astype(np.float32)
            if alpha_256.shape != (256, 256):
                alpha_256 = cv2.resize(alpha_256, (256, 256), interpolation=cv2.INTER_LINEAR)

            alpha = cv2.resize(alpha_256, (w, h), interpolation=cv2.INTER_CUBIC)
            alpha = np.clip((alpha - 0.24) / 0.40, 0.0, 1.0)
            k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
            alpha = cv2.morphologyEx(alpha, cv2.MORPH_CLOSE, k_close)
            alpha = cv2.GaussianBlur(alpha, (7, 7), 1.5)
            return np.clip(alpha, 0.0, 1.0)[..., None].astype(np.float32)
        except Exception:
            return _fallback_face_torso_alpha(w, h, face=face)
