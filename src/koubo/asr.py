"""基于 faster-whisper 的本地语音转写与字幕切分模块。"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

import numpy as np

from .config import resolve_ffmpeg_binaries

_TRAILING_PUNCT_RE = re.compile(r"[，。！？、；：,.!?;:\s]+$")
_SPLIT_PUNCT_CHARS = set("，。！？；：,.!?;")


def _extract_audio_f32_16k(video_path: Path, denoise: bool = True) -> np.ndarray:
    """用 ffmpeg 解码 16kHz 单声道 float32 音频（可选轻量高通与频谱降噪以提升口播识别率）。"""
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    af_args = ["-af", "highpass=f=75,lowpass=f=7600,afftdn=nf=-28"] if denoise else []
    cmd = [
        ffmpeg_bin,
        "-v",
        "error",
        "-i",
        str(video_path),
        "-vn",
        *af_args,
        "-ac",
        "1",
        "-ar",
        "16000",
        "-f",
        "f32le",
        "-",
    ]
    res = subprocess.run(cmd, capture_output=True)
    if res.returncode != 0 and denoise:
        # 兜底：若当前 ffmpeg 编译版缺少 afftdn，回退至纯净解码
        return _extract_audio_f32_16k(video_path, denoise=False)
    if res.returncode != 0:
        raise subprocess.CalledProcessError(res.returncode, cmd, res.stdout, res.stderr)
    return np.frombuffer(res.stdout, dtype=np.float32)


def load_hotwords(out_dir: Path, extra_hotwords: str | None = None) -> list[str]:
    """合并 CLI --hotwords 与项目目录 hotwords.txt 中的领域专有名词热词。"""
    raw_items: list[str] = []
    hw_file = out_dir / "hotwords.txt"
    if hw_file.is_file():
        for line in hw_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                raw_items.extend(re.split(r"[,，、;；\s]+", s))
    if extra_hotwords:
        raw_items.extend(re.split(r"[,，、;；]+", str(extra_hotwords)))
    cleaned: list[str] = []
    seen: set[str] = set()
    for w in raw_items:
        tok = w.strip()
        if tok and tok.lower() not in seen:
            seen.add(tok.lower())
            cleaned.append(tok)
    return cleaned


def _char_count(text: str) -> int:
    """按汉字/有效字符计算字幕长度（英文字母按 0.5 计）。"""
    score = 0.0
    for ch in text.strip():
        if "\u4e00" <= ch <= "\u9fff":
            score += 1.0
        elif not ch.isspace():
            score += 0.5
    return int(round(score))


def _load_whisper_model(model_size: str = "small"):
    from faster_whisper import WhisperModel

    try:
        return WhisperModel(model_size, device="cpu", compute_type="int8")
    except Exception as exc:
        if os.environ.get("HF_ENDPOINT"):
            raise
        print(f"直连 HuggingFace 下载模型失败 ({exc})，切换到 hf-mirror 重试...")
        os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
        return WhisperModel(model_size, device="cpu", compute_type="int8")


def _build_subtitles_from_words(
    segments_data: list[dict[str, Any]],
    max_chars: int = 14,
) -> list[dict[str, Any]]:
    """按词级时间戳切分字幕，单条不超过 max_chars 个汉字，遇标点断句并去除句末标点。"""
    subtitles: list[dict[str, Any]] = []

    for seg in segments_data:
        words = seg.get("words") or []
        if not words:
            clean = _TRAILING_PUNCT_RE.sub("", seg["text"].strip())
            if clean:
                subtitles.append(
                    {"start": round(seg["start"], 3), "end": round(seg["end"], 3), "text": clean}
                )
            continue

        buf_text = ""
        buf_start: float | None = None
        buf_end: float | None = None

        def flush() -> None:
            nonlocal buf_text, buf_start, buf_end
            clean = _TRAILING_PUNCT_RE.sub("", buf_text.strip())
            if clean and buf_start is not None and buf_end is not None:
                subtitles.append(
                    {"start": round(buf_start, 3), "end": round(buf_end, 3), "text": clean}
                )
            buf_text = ""
            buf_start = None
            buf_end = None

        for w in words:
            w_text = w["word"]
            w_start = float(w["start"])
            w_end = float(w["end"])
            stripped = w_text.strip()
            if not stripped:
                continue

            # 若仅是标点且已有缓冲，附加上去并立刻断句
            if all(ch in _SPLIT_PUNCT_CHARS for ch in stripped):
                flush()
                continue

            candidate = buf_text + w_text
            if buf_text and _char_count(_TRAILING_PUNCT_RE.sub("", candidate)) > max_chars:
                flush()
                buf_text = w_text.lstrip()
                buf_start = w_start
                buf_end = w_end
            else:
                if buf_start is None:
                    buf_start = w_start
                buf_text = candidate
                buf_end = w_end

            if any(ch in _SPLIT_PUNCT_CHARS for ch in w_text[-2:]):
                flush()

        flush()

    return subtitles


def transcribe_video(
    video_path: str | Path,
    out_dir: str | Path,
    model_size: str = "small",
    hotwords: str | None = None,
    denoise_asr: bool = True,
) -> dict[str, Any]:
    """对 cut.mp4 进行中文转写（支持领域热词注入与轻量前置降噪）并生成 transcript/subtitles。"""
    v_path = Path(video_path)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    hw_list = load_hotwords(out, extra_hotwords=hotwords)
    prompt = "以下是普通话的句子，使用简体中文。"
    if hw_list:
        prompt += " 专有名词与术语：" + "、".join(hw_list[:40]) + "。"
    hotwords_str = " ".join(hw_list[:40]) if hw_list else None

    model = _load_whisper_model(model_size=model_size)
    audio_arr = _extract_audio_f32_16k(v_path, denoise=denoise_asr)
    kwargs: dict[str, Any] = {
        "language": "zh",
        "word_timestamps": True,
        "vad_filter": True,
        "initial_prompt": prompt,
    }
    if hotwords_str:
        kwargs["hotwords"] = hotwords_str
    segments_iter, info = model.transcribe(audio_arr, **kwargs)

    segments_data: list[dict[str, Any]] = []
    txt_lines: list[str] = []

    for seg in segments_iter:
        words_list = [
            {"word": w.word, "start": round(w.start, 3), "end": round(w.end, 3), "prob": round(w.probability, 3)}
            for w in (seg.words or [])
        ]
        text_clean = seg.text.strip()
        segments_data.append(
            {
                "id": seg.id,
                "start": round(seg.start, 3),
                "end": round(seg.end, 3),
                "text": text_clean,
                "words": words_list,
            }
        )
        txt_lines.append(f"[{seg.start:06.2f}-{seg.end:06.2f}] {text_clean}")

    subtitles = _build_subtitles_from_words(segments_data, max_chars=14)

    transcript_payload = {
        "language": info.language,
        "language_probability": round(info.language_probability, 3),
        "duration": round(info.duration, 3),
        "segments": segments_data,
    }

    (out / "transcript.json").write_text(
        json.dumps(transcript_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out / "transcript.txt").write_text("\n".join(txt_lines) + ("\n" if txt_lines else ""), encoding="utf-8")
    (out / "subtitles.json").write_text(
        json.dumps(subtitles, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return {
        "segments_count": len(segments_data),
        "subtitles_count": len(subtitles),
        "duration": round(info.duration, 3),
    }
