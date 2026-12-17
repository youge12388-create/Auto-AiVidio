"""语音节奏骨架提取、词级对齐补全与画布声画锚点解析模块（Speech Sync）。

核心职责：
1. 在原片 `prep` 或 `tts generate` 产出语音与字幕后，基于真实音频波形（`voice_master.wav` / `cut.mp4` / `input.mp4`）
   与转写/字幕（`transcript.json` / `subtitles.json`）一次提取完整的**语音骨架** `output/speech_skeleton.json`：
   - 词级时间轴：优先消费 Whisper 词级 `words` 并用人声能量门限纠偏；当来源为 TTS/SRT 导致 `words` 为空时，
     基于真实音频有效发声区间 + 音节/字重自动生成高精度词/字级时间戳；
   - 停顿气口表（`pauses`）：按 10ms 能量自适应双门限检出换气（`breath`）、节拍气口（`beat`）与大章节停顿（`chapter_pause`）；
   - 人声重音峰（`emphasis_peaks`）：找出每句内显著高于均值能量的重音时刻及对应词，提示 AI 画面发力点；
   - 逐句语速与节奏画像（`lines`）：含字/秒语速、前后停顿时长与重音词清单；
   - 轻量化 20Hz 人声归一化能量包络（`energy_curve`），供自由画布 `ctx.speech.energy` 做确定性声画呼吸响应。
2. 提供 `locate_phrase_time` 与 `build_stage_speech_payload`，把导演画面稿中的换镜挂靠词和幕内动作词
   精确解析为秒数并注入自由画布运行时（`ctx.cues` / `ctx.cue("词")` / `ctx.speech`）。
"""

from __future__ import annotations

import json
import math
import re
import subprocess
from array import array
from pathlib import Path
from typing import Any

import numpy as np

from .config import resolve_ffmpeg_binaries
from .editorial import extract_project_seams, fix_whisper_onsets

_PUNCT_STRIP_RE = re.compile(r"[\s，,。.、！!？?：:；;“”\"'‘’（）()…\-—《》<>【】\[\]]+")
_UNIT_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9'’\-]*|\d+(?:\.\d+)?[%％×]?|[\u4e00-\u9fff]")


def _norm_key(text: str) -> str:
    return _PUNCT_STRIP_RE.sub("", str(text or "")).lower()


def _token_weight(tok: str) -> float:
    if re.fullmatch(r"[\u4e00-\u9fff]", tok):
        return 1.0
    if re.fullmatch(r"\d+(?:\.\d+)?", tok):
        return max(0.85, min(3.2, len(tok.replace(".", "")) * 0.72))
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9'’\-]*", tok):
        return max(1.0, min(3.4, len(tok) / 2.6))
    return 0.6


def _resolve_audio_source(proj: Path) -> Path | None:
    for name in ("voice_master.wav", "cut.mp4", "input.mp4"):
        p = proj / name
        if p.is_file():
            return p
    return None


def _analyze_audio_envelope(audio_path: Path) -> dict[str, Any]:
    """单次 ffmpeg 解码 16kHz 单声道音频，同时提取 10ms dB 序列、停顿气口与 20Hz 归一化能量包络。"""
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    proc = subprocess.run(
        [
            ffmpeg_bin,
            "-v",
            "error",
            "-i",
            str(audio_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "s16le",
            "-",
        ],
        capture_output=True,
        check=True,
    )
    raw = proc.stdout
    buf = array("h")
    buf.frombytes(raw[: len(raw) // 2 * 2])
    hop, win = 160, 480  # 10ms 步长，30ms 窗长
    if len(buf) < win:
        return {
            "duration": round(len(buf) / 16000.0, 3),
            "hop_sec": 0.01,
            "db_10ms": [],
            "threshold_db": -99.0,
            "p99_db": -99.0,
            "p5_db": -99.0,
            "silence_share": 0.0,
            "pauses": [],
            "energy_hz": 20,
            "energy_curve": [],
        }

    samples = np.frombuffer(buf, dtype=np.int16).astype(np.float32)
    n_frames = max(0, (len(samples) - win) // hop + 1)
    idx = np.arange(win)[None, :] + hop * np.arange(n_frames)[:, None]
    power = (samples[idx] ** 2).mean(axis=1) + 1.0
    db_arr = 10.0 * np.log10(power)
    db_list = db_arr.tolist()

    sorted_db = np.sort(db_arr)
    p99 = float(sorted_db[min(len(sorted_db) - 1, int(len(sorted_db) * 0.99))])
    p5 = float(sorted_db[min(len(sorted_db) - 1, int(len(sorted_db) * 0.05))])
    thr = max(p99 - 38.0, p5 + 6.0)
    voiced = [d > thr for d in db_list]

    # 抹平 < 40ms 的短毛刺
    i = 0
    while i < len(voiced):
        j = i
        while j < len(voiced) and voiced[j] == voiced[i]:
            j += 1
        if (j - i) < 4 and 0 < i and j < len(voiced):
            for k in range(i, j):
                voiced[k] = not voiced[i]
        i = j

    pauses: list[dict[str, Any]] = []
    start_idx: int | None = None
    for k, is_v in enumerate(voiced + [True]):
        if not is_v and start_idx is None:
            start_idx = k
        elif is_v and start_idx is not None:
            dur = (k - start_idx) * 0.01
            if dur >= 0.06:
                st = round(start_idx * 0.01, 3)
                ed = round(k * 0.01, 3)
                kind = "chapter_pause" if dur >= 0.60 else ("beat" if dur >= 0.30 else ("breath" if dur >= 0.14 else "micro"))
                pauses.append({
                    "start": st,
                    "end": ed,
                    "dur": round(dur, 3),
                    "kind": kind,
                })
            start_idx = None

    # 生成 20Hz（每 50ms 一点）归一化人声能量曲线 0.00..1.00，供自由画布确定性读取
    dyn_lo = thr
    dyn_span = max(8.0, p99 - dyn_lo)
    energy_curve: list[float] = []
    for k in range(0, len(db_list), 5):
        chunk = db_list[k : k + 5]
        val = (max(chunk) - dyn_lo) / dyn_span if chunk else 0.0
        energy_curve.append(round(max(0.0, min(1.0, val)), 3))

    duration = round(len(samples) / 16000.0, 3)
    sil_share = sum(p["dur"] for p in pauses) / max(1e-6, duration)
    return {
        "duration": duration,
        "hop_sec": 0.01,
        "db_10ms": db_list,
        "threshold_db": round(thr, 1),
        "p99_db": round(p99, 1),
        "p5_db": round(p5, 1),
        "silence_share": round(sil_share, 3),
        "pauses": pauses,
        "energy_hz": 20,
        "energy_curve": energy_curve,
    }


def _active_span_for_segment(
    start: float,
    end: float,
    db_10ms: list[float],
    threshold_db: float,
) -> tuple[float, float]:
    """裁剪句首与句尾的静音留白，把词级时间戳精准对齐到真实发声区间。"""
    if not db_10ms or end <= start + 0.05:
        return start, end
    i0 = max(0, min(len(db_10ms) - 1, int(math.floor(start * 100.0))))
    i1 = max(i0 + 1, min(len(db_10ms), int(math.ceil(end * 100.0))))
    active = [idx for idx in range(i0, i1) if db_10ms[idx] > threshold_db]
    if not active:
        return start, end
    s_new = max(start, active[0] * 0.01)
    e_new = min(end, (active[-1] + 1) * 0.01)
    if e_new - s_new < 0.08:
        return start, end
    return round(s_new, 3), round(e_new, 3)


def _interpolate_words_for_line(
    text: str,
    start: float,
    end: float,
    db_10ms: list[float],
    threshold_db: float,
) -> list[dict[str, Any]]:
    """当缺少 Whisper 词级时间戳（如 TTS/SRT）时，按真实音频活性区间 + 音节权重精准插值词级时间。"""
    toks = _UNIT_TOKEN_RE.findall(str(text or ""))
    if not toks:
        return []
    a_start, a_end = _active_span_for_segment(start, end, db_10ms, threshold_db)
    span = max(0.06, a_end - a_start)
    weights = [_token_weight(t) for t in toks]
    total_w = sum(weights) or float(len(toks))

    words: list[dict[str, Any]] = []
    cur = a_start
    for idx, (tok, w) in enumerate(zip(toks, weights)):
        nxt = a_end if idx == len(toks) - 1 else (cur + span * (w / total_w))
        words.append({
            "word": tok,
            "start": round(cur, 3),
            "end": round(max(cur + 0.02, nxt), 3),
            "interpolated": True,
        })
        cur = nxt
    return words


def _extract_line_emphasis(
    words: list[dict[str, Any]],
    db_10ms: list[float],
    threshold_db: float,
) -> list[dict[str, Any]]:
    """从单句人声能量曲线中识别显著加重语气的重音词（高于本句发声中位数 >= 2.8dB）。"""
    if not words or not db_10ms:
        return []
    word_dbs: list[tuple[dict[str, Any], float]] = []
    for w in words:
        i0 = max(0, min(len(db_10ms) - 1, int(w["start"] * 100.0)))
        i1 = max(i0 + 1, min(len(db_10ms), int(math.ceil(w["end"] * 100.0))))
        seg_db = db_10ms[i0:i1]
        if not seg_db:
            continue
        peak = float(max(seg_db))
        if peak > threshold_db + 3.0:
            word_dbs.append((w, peak))
    if len(word_dbs) < 2:
        return []
    vals = sorted(v for _, v in word_dbs)
    med = vals[len(vals) // 2]
    peaks: list[dict[str, Any]] = []
    for w, pk in word_dbs:
        boost = pk - med
        if boost >= 2.6:
            # 合并相邻 0.18s 内的重音字为连续重音词组
            if peaks and (w["start"] - peaks[-1]["end"]) <= 0.18:
                peaks[-1]["word"] += w["word"]
                peaks[-1]["end"] = w["end"]
                peaks[-1]["boost_db"] = round(max(peaks[-1]["boost_db"], boost), 1)
            else:
                peaks.append({
                    "word": w["word"],
                    "start": w["start"],
                    "end": w["end"],
                    "t": w["start"],
                    "boost_db": round(boost, 1),
                })
    peaks.sort(key=lambda x: -x["boost_db"])
    return sorted(peaks[:2], key=lambda x: x["t"])


def build_speech_skeleton(
    project_dir: str | Path,
    *,
    write: bool = True,
) -> dict[str, Any]:
    """提取项目的完整语音节奏骨架，落盘至 `output/speech_skeleton.json`。"""
    proj = Path(project_dir).resolve()
    sub_path = proj / "subtitles.json"
    tr_path = proj / "transcript.json"

    subtitles: list[dict[str, Any]] = []
    if sub_path.is_file():
        subtitles = json.loads(sub_path.read_text(encoding="utf-8"))
    transcript: dict[str, Any] = {}
    if tr_path.is_file():
        try:
            loaded = json.loads(tr_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                transcript = loaded
        except Exception:
            transcript = {}

    if not subtitles and transcript.get("segments"):
        subtitles = [
            {
                "start": round(float(s.get("start", 0.0)), 3),
                "end": round(float(s.get("end", 0.0)), 3),
                "text": str(s.get("text") or "").strip(),
            }
            for s in (transcript.get("segments") or [])
            if str(s.get("text") or "").strip()
        ]

    audio_src = _resolve_audio_source(proj)
    env: dict[str, Any] = {
        "duration": 0.0,
        "hop_sec": 0.01,
        "db_10ms": [],
        "threshold_db": -99.0,
        "p99_db": -99.0,
        "p5_db": -99.0,
        "silence_share": 0.0,
        "pauses": [],
        "energy_hz": 20,
        "energy_curve": [],
    }
    if audio_src is not None:
        try:
            env = _analyze_audio_envelope(audio_src)
        except Exception:
            pass

    # 收集已有 Whisper 词级时间轴
    raw_whisper_words: list[dict[str, Any]] = []
    for seg in (transcript.get("segments") or []):
        for w in (seg.get("words") or []):
            wt = str(w.get("word") or "").strip()
            if wt:
                ws = round(float(w.get("start", 0.0)), 3)
                we = round(max(ws + 0.02, float(w.get("end", ws + 0.05))), 3)
                raw_whisper_words.append({"word": wt, "start": ws, "end": we, "interpolated": False})

    pause_tuples = [(p["start"], p["end"]) for p in env["pauses"]]
    if raw_whisper_words and pause_tuples:
        fix_whisper_onsets(raw_whisper_words, pause_tuples)

    has_native_words = len(raw_whisper_words) > 0
    word_timing_source = "whisper_audio_fixed" if (has_native_words and pause_tuples) else (
        "whisper" if has_native_words else ("audio_aligned_interp" if env["db_10ms"] else "subtitle_interp")
    )

    lines_out: list[dict[str, Any]] = []
    all_words: list[dict[str, Any]] = []
    all_emphasis: list[dict[str, Any]] = []

    for idx, sub in enumerate(subtitles, start=1):
        st = round(float(sub.get("start", 0.0)), 3)
        ed = round(max(st + 0.05, float(sub.get("end", st + 1.0))), 3)
        text = str(sub.get("text") or "").strip()
        dur = round(max(0.05, ed - st), 3)

        if has_native_words:
            line_words = [
                dict(w) for w in raw_whisper_words
                if (w["start"] + w["end"]) * 0.5 >= st - 0.06 and (w["start"] + w["end"]) * 0.5 <= ed + 0.06
            ]
            if not line_words:
                line_words = _interpolate_words_for_line(text, st, ed, env["db_10ms"], env["threshold_db"])
        else:
            line_words = _interpolate_words_for_line(text, st, ed, env["db_10ms"], env["threshold_db"])

        all_words.extend(line_words)
        char_cnt = len(_norm_key(text))
        cps = round(char_cnt / max(0.2, dur), 2)
        pace = "fast" if cps >= 6.2 else ("slow" if cps <= 3.6 else "normal")

        prev_end = float(subtitles[idx - 2]["end"]) if idx >= 2 else 0.0
        next_start = float(subtitles[idx]["start"]) if idx < len(subtitles) else max(ed, env["duration"])
        pause_before = round(max(0.0, st - prev_end), 3)
        pause_after = round(max(0.0, next_start - ed), 3)

        # 也结合波形停顿修正前后气口
        for p in env["pauses"]:
            if abs(p["end"] - st) <= 0.14:
                pause_before = round(max(pause_before, p["dur"]), 3)
            if abs(p["start"] - ed) <= 0.14:
                pause_after = round(max(pause_after, p["dur"]), 3)

        emp = _extract_line_emphasis(line_words, env["db_10ms"], env["threshold_db"])
        for e_item in emp:
            all_emphasis.append({"line_index": idx, **e_item})

        lines_out.append({
            "index": idx,
            "start": st,
            "end": ed,
            "dur": dur,
            "text": text,
            "cps": cps,
            "pace": pace,
            "pause_before": pause_before,
            "pause_after": pause_after,
            "emphasis": emp,
            "words": line_words,
        })

    duration = round(
        max(
            float(env["duration"] or 0.0),
            max((ln["end"] for ln in lines_out), default=0.0),
        ),
        3,
    )
    seams, _ = extract_project_seams(proj, w0=0.0, w1=duration or None)

    significant_pauses = [p for p in env["pauses"] if p["dur"] >= 0.14]
    avg_cps = round(
        sum(ln["cps"] for ln in lines_out) / max(1, len(lines_out)),
        2,
    ) if lines_out else 0.0

    skeleton: dict[str, Any] = {
        "project": proj.name,
        "audio_source": audio_src.name if audio_src is not None else "",
        "duration": duration,
        "word_timing_source": word_timing_source,
        "summary": {
            "line_count": len(lines_out),
            "word_count": len(all_words),
            "avg_cps": avg_cps,
            "significant_pause_count": len(significant_pauses),
            "emphasis_peak_count": len(all_emphasis),
            "roughcut_seam_count": len(seams),
            "silence_share": env["silence_share"],
        },
        "pauses": significant_pauses,
        "emphasis_peaks": all_emphasis,
        "seams": seams,
        "lines": lines_out,
        "energy_hz": env["energy_hz"],
        "energy_curve": env["energy_curve"],
    }

    out_path = proj / "output" / "speech_skeleton.json"
    if write:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(skeleton, ensure_ascii=False, indent=2), encoding="utf-8")
    skeleton["skeleton_path"] = str(out_path)
    return skeleton


def locate_phrase_time(
    skeleton: dict[str, Any],
    phrase: str,
    *,
    window_start: float | None = None,
    window_end: float | None = None,
    occurrence: int | None = None,
    snap_pause: bool = False,
    offset_ms: float = 0.0,
) -> dict[str, Any] | None:
    """在语音骨架中精确定位指定词/短语的真实出口时刻。

    - 支持优先在 `[window_start, window_end]` 范围内匹配，防止全文重名短语误命中；
    - `snap_pause=True`（整屏切镜）时：若目标词前方 <= 0.35s 存在 >= 0.12s 气口停顿，自动提前 0.12s 吸进停顿；
    - `snap_pause=False`（幕内动效/叠字）时：严格贴合该词开口瞬间（叠加可选 `offset_ms`）。
    """
    target = _norm_key(phrase)
    if not target:
        return None

    all_words: list[dict[str, Any]] = []
    for ln in (skeleton.get("lines") or []):
        for w in (ln.get("words") or []):
            wt = _norm_key(w.get("word", ""))
            if wt:
                all_words.append({
                    "norm": wt,
                    "raw": str(w.get("word", "")),
                    "start": float(w.get("start", 0.0)),
                    "end": float(w.get("end", 0.0)),
                    "line_index": int(ln.get("index", 0)),
                    "line_text": str(ln.get("text", "")),
                })

    if not all_words:
        return None

    # 展开到字符级映射，确保跨多字/词组短语 100% 精准定位首尾词
    chars: list[tuple[str, int]] = []
    for w_idx, w in enumerate(all_words):
        for ch in w["norm"]:
            chars.append((ch, w_idx))
    flat = "".join(ch for ch, _ in chars)

    matches: list[dict[str, Any]] = []
    pos = 0
    while True:
        k = flat.find(target, pos)
        if k < 0:
            break
        w0 = all_words[chars[k][1]]
        w1 = all_words[chars[k + len(target) - 1][1]]
        matches.append({
            "phrase": phrase,
            "raw_start": round(w0["start"], 3),
            "raw_end": round(w1["end"], 3),
            "line_index": w0["line_index"],
            "line_text": w0["line_text"],
        })
        pos = k + 1

    if not matches:
        return None

    # 幕内动作严格使用半开区间。换镜允许微小的提前量，优先选择距切点最近的词。
    pad = 0.45 if snap_pause else 0.0
    lo = float(window_start) - pad if window_start is not None else -1e9
    hi = float(window_end) + pad if window_end is not None else 1e9
    in_win = [m for m in matches if lo <= m["raw_start"] < hi]
    if not in_win:
        return None
    if occurrence is not None:
        if type(occurrence) is not int or not 1 <= occurrence <= len(in_win):
            return None
        picked = in_win[occurrence - 1]
    elif snap_pause and window_start is not None:
        picked = min(in_win, key=lambda m: abs(m["raw_start"] - window_start))
    else:
        picked = in_win[0]

    t_resolved = picked["raw_start"]
    snapped_to_pause = False
    if snap_pause:
        for p in (skeleton.get("pauses") or []):
            p_end = float(p.get("end", 0.0))
            p_start = float(p.get("start", 0.0))
            p_dur = float(p.get("dur", 0.0))
            if p_dur >= 0.12 and 0.0 <= (picked["raw_start"] - p_end) <= 0.35:
                # 提前 ~120ms 落进停顿，但不越过停顿起点
                t_resolved = max(p_start + 0.02, p_end - 0.12)
                snapped_to_pause = True
                break

    t_resolved = round(max(0.0, t_resolved + float(offset_ms) / 1000.0), 3)
    return {
        **picked,
        "matches_in_window": len(in_win),
        "t": t_resolved,
        "snapped_to_pause": snapped_to_pause,
    }


def build_stage_speech_payload(
    proj: Path | None,
    storyboard: dict[str, Any],
) -> dict[str, Any]:
    """为自由画布运行时构造紧凑的 `_speech` 负载（词级时间 + 停顿 + 20Hz 能量包络 + 每幕解析好的语音锚点）。"""
    if proj is None:
        return {}
    sk_path = proj / "output" / "speech_skeleton.json"
    skeleton: dict[str, Any] | None = None
    has_sub_or_tr = (proj / "subtitles.json").is_file() or (proj / "transcript.json").is_file()
    if sk_path.is_file():
        try:
            sk_mtime = sk_path.stat().st_mtime
            stale = any(
                (proj / name).is_file() and sk_mtime + 1e-3 < (proj / name).stat().st_mtime
                for name in ("subtitles.json", "transcript.json", "cut.mp4", "voice_master.wav")
            )
            if stale and has_sub_or_tr:
                skeleton = build_speech_skeleton(proj, write=True)
            else:
                skeleton = json.loads(sk_path.read_text(encoding="utf-8"))
        except Exception:
            skeleton = None
            if has_sub_or_tr:
                try:
                    skeleton = build_speech_skeleton(proj, write=False)
                except Exception:
                    skeleton = None
    elif has_sub_or_tr:
        try:
            skeleton = build_speech_skeleton(proj, write=False)
        except Exception:
            skeleton = None

    if not isinstance(skeleton, dict):
        return {}

    compact_words: list[dict[str, Any]] = []
    for ln in (skeleton.get("lines") or []):
        for w in (ln.get("words") or []):
            compact_words.append({
                "w": w.get("word", ""),
                "s": round(float(w.get("start", 0.0)), 3),
                "e": round(float(w.get("end", 0.0)), 3),
            })

    # 为每个场景解析 speech_cues（兼容已经写好 local_t/t 或只写 at_word 的场景）
    scene_cues: dict[str, dict[str, float]] = {}
    for idx, sc in enumerate(storyboard.get("scenes") or []):
        if not isinstance(sc, dict):
            continue
        sid = str(sc.get("id") or sc.get("renderer") or f"s{idx + 1:02d}")
        st = float(sc.get("start", 0.0))
        ed = float(sc.get("end", st + 1.0))
        cue_map: dict[str, float] = {}
        raw_cues = sc.get("speech_cues") or []
        if isinstance(raw_cues, list):
            for c_idx, cue in enumerate(raw_cues):
                if not isinstance(cue, dict):
                    continue
                key = str(cue.get("id") or cue.get("key") or cue.get("at_word") or f"cue_{c_idx + 1}").strip()
                word = str(cue.get("at_word") or cue.get("word") or "").strip()
                lt: float | None = None
                if cue.get("local_t") is not None:
                    lt = round(float(cue["local_t"]), 3)
                elif cue.get("t") is not None:
                    lt = round(float(cue["t"]) - st, 3)
                elif word:
                    hit = locate_phrase_time(
                        skeleton,
                        word,
                        window_start=st,
                        window_end=ed,
                        snap_pause=False,
                        occurrence=cue.get("occurrence"),
                        offset_ms=float(cue.get("offset_ms") or 0.0),
                    )
                    if hit is not None:
                        lt = round(float(hit["t"]) - st, 3)
                if lt is not None:
                    cue_map[key] = lt
                    if word and word not in cue_map:
                        cue_map[word] = lt
        elif isinstance(raw_cues, dict):
            for k, v in raw_cues.items():
                if isinstance(v, (int, float)):
                    cue_map[str(k)] = round(float(v), 3)
        if cue_map:
            scene_cues[sid] = cue_map

    return {
        "duration": skeleton.get("duration", 0.0),
        "word_timing_source": skeleton.get("word_timing_source", ""),
        "words": compact_words,
        "pauses": skeleton.get("pauses") or [],
        "emphasis_peaks": [
            {"w": e.get("word", ""), "t": e.get("t", 0.0), "db": e.get("boost_db", 0.0)}
            for e in (skeleton.get("emphasis_peaks") or [])
        ],
        "energy_hz": int(skeleton.get("energy_hz") or 20),
        "energy_curve": skeleton.get("energy_curve") or [],
        "scene_cues": scene_cues,
    }


def format_speech_skeleton_brief(skeleton: dict[str, Any]) -> str:
    """将语音骨架格式化为低 token、高信息密度的纯文本，供 `make_video.py brief` 展示。"""
    sm = skeleton.get("summary") or {}
    lines_txt = [
        f"[语音骨架] 音频源: {skeleton.get('audio_source') or '无音频(纯字幕)'} | "
        f"词级来源: {skeleton.get('word_timing_source', '')} | "
        f"均速: {sm.get('avg_cps', 0)} 字/秒 | 气口停顿: {sm.get('significant_pause_count', 0)} 处 | "
        f"重音峰: {sm.get('emphasis_peak_count', 0)} 处 | 粗剪接缝: {sm.get('roughcut_seam_count', 0)} 处",
    ]
    seams = skeleton.get("seams") or []
    if seams:
        lines_txt.append("  粗剪接缝时刻: " + ", ".join(f"{t:.2f}s" for t in seams[:12]))
    for ln in (skeleton.get("lines") or []):
        tags: list[str] = []
        if float(ln.get("pause_before") or 0.0) >= 0.25:
            tags.append(f"前气口{ln['pause_before']:.2f}s")
        if ln.get("pace") == "fast":
            tags.append(f"快语速{ln['cps']}字/s")
        elif ln.get("pace") == "slow":
            tags.append(f"慢语速{ln['cps']}字/s")
        emps = ln.get("emphasis") or []
        if emps:
            emp_str = "/".join(f"「{e['word']}」@{e['t']:.2f}s" for e in emps)
            tags.append(f"重音:{emp_str}")
        if float(ln.get("pause_after") or 0.0) >= 0.30:
            tags.append(f"后停顿{ln['pause_after']:.2f}s")
        tag_part = f"  [{'; '.join(tags)}]" if tags else ""
        lines_txt.append(f"  {ln['index']:02d} [{ln['start']:5.2f}-{ln['end']:5.2f}s] {ln['text']}{tag_part}")
    return "\n".join(lines_txt)
