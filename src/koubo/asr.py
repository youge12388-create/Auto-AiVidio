"""基于 faster-whisper 的本地语音转写与字幕切分模块。"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import numpy as np

from .config import resolve_ffmpeg_binaries

_TRAILING_PUNCT_RE = re.compile(r"[，。！？、；：,.!?;:\s]+$")
_SPLIT_PUNCT_CHARS = set("，。！？；：,.!?;")
_SRT_TIME_RE = re.compile(
    r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})"
)
_SRT_TAG_RE = re.compile(r"<[^>]+>|\{[^}]+\}")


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

    cpu_threads = min(8, max(4, (os.cpu_count() or 4) // 2))
    try:
        return WhisperModel(model_size, device="cpu", compute_type="int8", cpu_threads=cpu_threads)
    except Exception as exc:
        if os.environ.get("HF_ENDPOINT"):
            raise
        print(f"直连 HuggingFace 下载模型失败 ({exc})，切换到 hf-mirror 重试...")
        os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
        return WhisperModel(model_size, device="cpu", compute_type="int8", cpu_threads=cpu_threads)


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


def _decode_srt_bytes(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk", "utf-16"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _hms_ms_to_sec(h: str, m: str, s: str, ms: str) -> float:
    ms_val = int(ms.ljust(3, "0")[:3])
    return int(h) * 3600.0 + int(m) * 60.0 + int(s) + ms_val / 1000.0


def _split_long_srt_entry(start: float, end: float, text: str, max_chars: int) -> list[dict[str, Any]]:
    """当显式开启 max_chars 拆行时，按标点或字数比例把超长 SRT 句拆分为短字幕条。"""
    if max_chars <= 0 or _char_count(text) <= max_chars:
        clean = _TRAILING_PUNCT_RE.sub("", text.strip())
        return [{"start": round(start, 3), "end": round(end, 3), "text": clean}] if clean else []

    raw_parts = [p.strip() for p in re.split(r"[，。！？；：,.!?;]+", text) if p.strip()]
    merged: list[str] = []
    for part in raw_parts:
        if merged and _char_count(merged[-1] + " " + part) <= max_chars:
            merged[-1] = merged[-1] + " " + part
        else:
            # 单个子句本身仍超长时对半切
            cur = part
            while _char_count(cur) > max_chars and len(cur) >= 6:
                cut = max(2, len(cur) // 2)
                merged.append(cur[:cut].strip())
                cur = cur[cut:].strip()
            if cur:
                merged.append(cur)

    if not merged:
        return []
    weights = [max(1, _char_count(p)) for p in merged]
    total_w = float(sum(weights))
    dur = max(0.05, end - start)
    cursor = start
    out: list[dict[str, Any]] = []
    for idx, (part, w) in enumerate(zip(merged, weights)):
        seg_end = end if idx == len(merged) - 1 else cursor + dur * (w / total_w)
        clean = _TRAILING_PUNCT_RE.sub("", part.strip())
        if clean:
            out.append({"start": round(cursor, 3), "end": round(max(cursor + 0.04, seg_end), 3), "text": clean})
        cursor = seg_end
    return out


def parse_srt_text(
    srt_text: str,
    *,
    strip_trailing_punct: bool = True,
    max_chars: int = 0,
) -> list[dict[str, Any]]:
    """解析标准 SRT 字幕文本（兼容剪映导出、逗号/小数点毫秒、多行字幕与常见样式标签）。"""
    normalized = srt_text.replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n\s*\n", normalized.strip())
    entries: list[dict[str, Any]] = []

    for block in blocks:
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue
        ts_idx = -1
        ts_match = None
        for i, ln in enumerate(lines[:3]):
            m = _SRT_TIME_RE.search(ln)
            if m:
                ts_idx = i
                ts_match = m
                break
        if ts_match is None or ts_idx + 1 >= len(lines):
            continue

        st = _hms_ms_to_sec(*ts_match.groups()[:4])
        ed = _hms_ms_to_sec(*ts_match.groups()[4:])
        if ed <= st:
            ed = st + 0.25

        body_lines = [_SRT_TAG_RE.sub("", ln).strip() for ln in lines[ts_idx + 1 :]]
        raw_text = " ".join(ln for ln in body_lines if ln).strip()
        if not raw_text:
            continue

        if max_chars > 0:
            entries.extend(_split_long_srt_entry(st, ed, raw_text, max_chars=max_chars))
        else:
            text_out = _TRAILING_PUNCT_RE.sub("", raw_text) if strip_trailing_punct else raw_text
            text_out = text_out.strip()
            if text_out:
                entries.append({"start": round(st, 3), "end": round(ed, 3), "text": text_out})

    entries.sort(key=lambda item: (item["start"], item["end"]))
    return entries


def import_srt_subtitles(
    srt_path: str | Path,
    out_dir: str | Path,
    *,
    duration: float | None = None,
    max_chars: int = 0,
    strip_trailing_punct: bool = True,
) -> dict[str, Any]:
    """直接导入剪映/人工校对好的 .srt 字幕，跳过 Whisper 转写并生成标准的 transcript/subtitles 文件。"""
    src = Path(srt_path).resolve()
    if not src.is_file():
        raise FileNotFoundError(f"找不到 SRT 字幕文件: {src}")

    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)

    # 归档一份 input.srt 留在项目目录下方便追溯与回滚
    archived_srt = out / "input.srt"
    if src != archived_srt.resolve():
        shutil.copy2(src, archived_srt)

    raw_text = _decode_srt_bytes(src.read_bytes())
    subtitles = parse_srt_text(
        raw_text,
        strip_trailing_punct=strip_trailing_punct,
        max_chars=max_chars,
    )
    if not subtitles:
        raise ValueError(f"SRT 文件中未解析到任何有效字幕条目: {src}")

    # 若提供了视频时长，温和钳位越界尾帧
    if duration is not None and duration > 0:
        clamped: list[dict[str, Any]] = []
        for item in subtitles:
            st = min(max(0.0, float(item["start"])), max(0.0, duration - 0.05))
            ed = min(max(st + 0.05, float(item["end"])), duration)
            clamped.append({"start": round(st, 3), "end": round(ed, 3), "text": item["text"]})
        subtitles = clamped

    segments_data: list[dict[str, Any]] = []
    txt_lines: list[str] = []
    for idx, item in enumerate(subtitles):
        st = float(item["start"])
        ed = float(item["end"])
        text = str(item["text"])
        segments_data.append(
            {
                "id": idx,
                "start": round(st, 3),
                "end": round(ed, 3),
                "text": text,
                "words": [],
            }
        )
        txt_lines.append(f"[{st:06.2f}-{ed:06.2f}] {text}")

    inferred_dur = round(
        float(duration) if (duration is not None and duration > 0) else max(float(s["end"]) for s in subtitles),
        3,
    )
    transcript_payload = {
        "language": "zh",
        "language_probability": 1.0,
        "source": "srt",
        "srt_file": archived_srt.name,
        "duration": inferred_dur,
        "segments": segments_data,
    }

    (out / "transcript.json").write_text(
        json.dumps(transcript_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out / "transcript.txt").write_text("\n".join(txt_lines) + "\n", encoding="utf-8")
    (out / "subtitles.json").write_text(
        json.dumps(subtitles, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return {
        "source": "srt",
        "srt_path": str(archived_srt),
        "segments_count": len(segments_data),
        "subtitles_count": len(subtitles),
        "duration": inferred_dur,
    }
