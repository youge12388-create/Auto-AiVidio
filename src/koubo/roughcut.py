"""文本级口播粗剪模块：基于 ASR 词级时间戳自动识别口癖、NG 重录句与超长气口，并无损重算字幕时间轴。"""

from __future__ import annotations

import difflib
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .asr import _build_subtitles_from_words
from .config import resolve_ffmpeg_binaries
from .probe import probe_video

_PUNCT_RE = re.compile(r"[，。！？、；：,.!?;:\s\"'“”‘’（）()\-—…]+")

# 仅在整句独立出现或句首带停顿孤立出现时才标记的中文口播填充词（严格防误删正常语义）
_STANDALONE_FILLERS = {
    "呃",
    "嗯",
    "啊",
    "哦",
    "唉",
    "哎",
    "那个",
    "嗯哼",
    "呃那个",
    "嗯那个",
    "就是说",
    "然后呢",
    "对吧",
    "其实吧",
}

_LEADING_FILLERS = {"呃", "嗯", "啊", "唉", "那个", "嗯哼"}


def _clean_text(text: str) -> str:
    return _PUNCT_RE.sub("", (text or "").strip()).lower()


def _merge_intervals(intervals: list[tuple[float, float]], eps: float = 0.04) -> list[tuple[float, float]]:
    valid = sorted((float(a), float(b)) for a, b in intervals if b > a + 0.01)
    if not valid:
        return []
    merged: list[tuple[float, float]] = [valid[0]]
    for a, b in valid[1:]:
        pa, pb = merged[-1]
        if a <= pb + eps:
            merged[-1] = (pa, max(pb, b))
        else:
            merged.append((a, b))
    return [(round(a, 3), round(b, 3)) for a, b in merged]


def _subtract_intervals(
    total_dur: float,
    cuts: list[tuple[float, float]],
    min_keep: float = 0.12,
) -> list[tuple[float, float]]:
    merged_cuts = _merge_intervals(cuts, eps=0.03)
    keeps: list[tuple[float, float]] = []
    cursor = 0.0
    for ca, cb in merged_cuts:
        ca_c = max(0.0, min(total_dur, ca))
        cb_c = max(0.0, min(total_dur, cb))
        if ca_c - cursor >= min_keep:
            keeps.append((round(cursor, 3), round(ca_c, 3)))
        cursor = max(cursor, cb_c)
    if total_dur - cursor >= min_keep:
        keeps.append((round(cursor, 3), round(total_dur, 3)))
    return keeps


def analyze_roughcut(
    project_dir: str | Path,
    max_pause: float = 0.50,
    pause_pad: float = 0.12,
    remove_fillers: bool = True,
    remove_retakes: bool = True,
    write: bool = True,
) -> dict[str, Any]:
    """分析 transcript.json 生成可人工/AI 审定的文本粗剪方案 roughcut_plan.json。"""
    proj = Path(project_dir).resolve()
    tr_path = proj / "transcript.json"
    cut_path = proj / "cut.mp4"
    if not tr_path.is_file():
        raise FileNotFoundError(f"找不到转写文件: {tr_path}，请先运行 prep。")

    transcript = json.loads(tr_path.read_text(encoding="utf-8"))
    segments: list[dict[str, Any]] = transcript.get("segments") or []
    duration = float(probe_video(cut_path)["duration"]) if cut_path.is_file() else float(transcript.get("duration") or 0.0)
    if duration <= 0.0 and segments:
        duration = max(float(s.get("end", 0.0)) for s in segments)

    candidates: list[dict[str, Any]] = []
    cid = 1

    # 1. 检测整句口癖与 NG 卡壳重录句
    marked_seg_ids: set[int] = set()
    for i, seg in enumerate(segments):
        st = float(seg.get("start", 0.0))
        ed = float(seg.get("end", st))
        raw_text = str(seg.get("text", "")).strip()
        clean = _clean_text(raw_text)
        if not clean or ed <= st + 0.04:
            continue

        # 1a. 整句孤立口癖
        if remove_fillers and clean in _STANDALONE_FILLERS and (ed - st) <= 1.4:
            marked_seg_ids.add(i)
            candidates.append({
                "id": f"cut_{cid:03d}",
                "start": round(st, 3),
                "end": round(ed, 3),
                "duration": round(ed - st, 3),
                "reason": "filler_standalone",
                "text": raw_text,
                "action": "cut",
                "confidence": 0.92,
            })
            cid += 1
            continue

        # 1b. 相邻句 NG 卡壳/重复重说检测
        if remove_retakes and i + 1 < len(segments):
            nxt = segments[i + 1]
            n_st = float(nxt.get("start", ed))
            n_clean = _clean_text(str(nxt.get("text", "")))
            gap = n_st - ed
            if n_clean and gap < 3.2:
                is_prefix_retake = (
                    len(clean) >= 2
                    and len(n_clean) >= len(clean)
                    and (
                        n_clean.startswith(clean)
                        or (len(clean) >= 3 and n_clean[: len(clean)] == clean)
                    )
                )
                ratio = difflib.SequenceMatcher(None, clean, n_clean).ratio() if (len(clean) >= 4 and len(n_clean) >= 4) else 0.0
                is_full_retake = ratio >= 0.78 and len(n_clean) >= int(len(clean) * 0.85)
                if is_prefix_retake or is_full_retake:
                    marked_seg_ids.add(i)
                    candidates.append({
                        "id": f"cut_{cid:03d}",
                        "start": round(st, 3),
                        "end": round(max(ed, min(n_st - 0.04, ed + 0.12)), 3),
                        "duration": round(ed - st, 3),
                        "reason": "retake_ng",
                        "text": raw_text,
                        "replaced_by": str(nxt.get("text", "")).strip(),
                        "similarity": round(max(ratio, 0.95 if is_prefix_retake else ratio), 3),
                        "action": "cut",
                        "confidence": 0.88 if is_prefix_retake else 0.82,
                    })
                    cid += 1
                    continue

        # 1c. 句首孤立口癖词（仅当词后停顿 >= 0.16s 时才安全切掉）
        words = seg.get("words") or []
        if remove_fillers and len(words) >= 2:
            w0 = words[0]
            w1 = words[1]
            w0_clean = _clean_text(str(w0.get("word", "")))
            w0_st = float(w0.get("start", st))
            w0_ed = float(w0.get("end", w0_st))
            w1_st = float(w1.get("start", w0_ed))
            if w0_clean in _LEADING_FILLERS and (w1_st - w0_ed) >= 0.16 and (w0_ed - w0_st) <= 0.75:
                cut_ed = round(min(w1_st - 0.04, w0_ed + 0.06), 3)
                if cut_ed > w0_st + 0.05:
                    candidates.append({
                        "id": f"cut_{cid:03d}",
                        "start": round(w0_st, 3),
                        "end": cut_ed,
                        "duration": round(cut_ed - w0_st, 3),
                        "reason": "filler_leading",
                        "text": str(w0.get("word", "")).strip(),
                        "action": "cut",
                        "confidence": 0.85,
                    })
                    cid += 1

    # 2. 检测句间长停顿气口（保留前后 pause_pad 自然呼吸余量）
    if max_pause > 0.0:
        for i in range(len(segments) - 1):
            if i in marked_seg_ids:
                continue
            cur_ed = float(segments[i].get("end", 0.0))
            nxt_st = float(segments[i + 1].get("start", cur_ed))
            gap = nxt_st - cur_ed
            if gap > max_pause:
                trim_a = round(cur_ed + pause_pad, 3)
                trim_b = round(nxt_st - pause_pad, 3)
                if trim_b - trim_a >= 0.22:
                    candidates.append({
                        "id": f"cut_{cid:03d}",
                        "start": trim_a,
                        "end": trim_b,
                        "duration": round(trim_b - trim_a, 3),
                        "reason": "long_pause",
                        "text": f"[停顿 {gap:.2f}s]",
                        "action": "cut",
                        "confidence": 0.90,
                    })
                    cid += 1

    candidates.sort(key=lambda x: (x["start"], x["end"]))
    active_cuts = [(c["start"], c["end"]) for c in candidates if c.get("action") == "cut"]
    keep_intervals = _subtract_intervals(duration, active_cuts)
    est_new_dur = round(sum(b - a for a, b in keep_intervals), 3)
    saved_sec = round(max(0.0, duration - est_new_dur), 3)

    plan = {
        "project": proj.name,
        "original_duration": round(duration, 3),
        "estimated_duration": est_new_dur,
        "saved_sec": saved_sec,
        "params": {
            "max_pause": max_pause,
            "pause_pad": pause_pad,
            "remove_fillers": remove_fillers,
            "remove_retakes": remove_retakes,
        },
        "summary": {
            "total_candidates": len(candidates),
            "fillers_count": sum(1 for c in candidates if c["reason"].startswith("filler")),
            "retakes_count": sum(1 for c in candidates if c["reason"] == "retake_ng"),
            "long_pauses_count": sum(1 for c in candidates if c["reason"] == "long_pause"),
            "keep_segments_count": len(keep_intervals),
        },
        "cuts": candidates,
        "keep_intervals": keep_intervals,
    }
    plan_path = proj / "roughcut_plan.json"
    if write:
        plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    plan["plan_path"] = str(plan_path)
    return plan


def _map_span_through_keeps(
    start: float,
    end: float,
    keep_intervals: list[tuple[float, float]],
) -> tuple[float, float] | None:
    """将原始时间区间 [start, end] 映射到重剪后的连续时间轴；若完全落在被裁区间则返回 None。"""
    if end <= start:
        return None
    out_start: float | None = None
    out_end: float | None = None
    offset = 0.0
    for ka, kb in keep_intervals:
        ov_a = max(start, ka)
        ov_b = min(end, kb)
        if ov_b > ov_a + 1e-4:
            mapped_a = offset + (ov_a - ka)
            mapped_b = offset + (ov_b - ka)
            if out_start is None:
                out_start = mapped_a
            out_end = mapped_b
        offset += kb - ka
    if out_start is None or out_end is None or out_end - out_start < 0.02:
        return None
    return round(out_start, 3), round(out_end, 3)


def remap_transcript_and_subtitles(
    transcript: dict[str, Any],
    keep_intervals: list[tuple[float, float]],
) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
    """根据 keep_intervals 精确重算 transcript、subtitles 与纯文本台词，无需重跑 ASR。"""
    new_segments: list[dict[str, Any]] = []
    txt_lines: list[str] = []

    for seg in transcript.get("segments") or []:
        words = seg.get("words") or []
        if words:
            kept_words: list[dict[str, Any]] = []
            for w in words:
                span = _map_span_through_keeps(float(w["start"]), float(w["end"]), keep_intervals)
                if span is not None:
                    kept_words.append({
                        **w,
                        "start": span[0],
                        "end": span[1],
                    })
            if not kept_words:
                continue
            seg_text = "".join(str(w.get("word", "")) for w in kept_words).strip()
            if not seg_text:
                continue
            s0 = kept_words[0]["start"]
            s1 = kept_words[-1]["end"]
            new_segments.append({
                "id": len(new_segments),
                "start": s0,
                "end": s1,
                "text": seg_text,
                "words": kept_words,
            })
            txt_lines.append(f"[{s0:06.2f}-{s1:06.2f}] {seg_text}")
        else:
            span = _map_span_through_keeps(float(seg["start"]), float(seg["end"]), keep_intervals)
            if span is None:
                continue
            seg_text = str(seg.get("text", "")).strip()
            if not seg_text:
                continue
            new_segments.append({
                "id": len(new_segments),
                "start": span[0],
                "end": span[1],
                "text": seg_text,
                "words": [],
            })
            txt_lines.append(f"[{span[0]:06.2f}-{span[1]:06.2f}] {seg_text}")

    new_dur = round(sum(b - a for a, b in keep_intervals), 3)
    new_transcript = {
        **transcript,
        "duration": new_dur,
        "segments": new_segments,
    }
    new_subtitles = _build_subtitles_from_words(new_segments, max_chars=14)
    return new_transcript, new_subtitles, txt_lines


def apply_roughcut(
    project_dir: str | Path,
    plan_path: str | Path | None = None,
) -> dict[str, Any]:
    """按 roughcut_plan.json（自动备份 cut_raw.mp4 可回滚）执行视频重剪并同步重算字幕时间轴。"""
    proj = Path(project_dir).resolve()
    p_path = Path(plan_path).resolve() if plan_path else (proj / "roughcut_plan.json")
    if not p_path.is_file():
        raise FileNotFoundError(f"找不到粗剪方案: {p_path}，请先运行 roughcut（分析模式）生成。")

    plan = json.loads(p_path.read_text(encoding="utf-8"))
    cut_path = proj / "cut.mp4"
    raw_backup = proj / "cut_raw.mp4"
    tr_path = proj / "transcript.json"
    tr_raw_backup = proj / "transcript_raw.json"
    sub_path = proj / "subtitles.json"
    sub_raw_backup = proj / "subtitles_raw.json"

    # 若存在 cut_raw.mp4，始终从原始未粗剪底片重切，避免二次压缩与重复偏移
    src_video = raw_backup if raw_backup.is_file() else cut_path
    src_tr = tr_raw_backup if tr_raw_backup.is_file() else tr_path
    if not src_video.is_file() or not src_tr.is_file():
        raise FileNotFoundError("缺少 cut.mp4 或 transcript.json，请先运行 prep。")

    orig_dur = float(probe_video(src_video)["duration"])
    active_cuts = [(float(c["start"]), float(c["end"])) for c in (plan.get("cuts") or []) if c.get("action") == "cut"]
    keep_intervals = _subtract_intervals(orig_dur, active_cuts)
    if not keep_intervals:
        raise RuntimeError("粗剪后未保留任何有效视频段，请检查 roughcut_plan.json 中的 action 设置。")

    if not active_cuts:
        return {
            "applied": False,
            "reason": "no_active_cuts",
            "original_duration": round(orig_dur, 3),
            "new_duration": round(orig_dur, 3),
            "saved_sec": 0.0,
        }

    # 首次应用时无损备份原片与转写，支持一键 --restore 回滚
    if not raw_backup.is_file():
        shutil.copy2(cut_path, raw_backup)
    if not tr_raw_backup.is_file() and tr_path.is_file():
        shutil.copy2(tr_path, tr_raw_backup)
    if not sub_raw_backup.is_file() and sub_path.is_file():
        shutil.copy2(sub_path, sub_raw_backup)

    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    filter_lines: list[str] = []
    concat_inputs: list[str] = []
    for idx, (ka, kb) in enumerate(keep_intervals):
        filter_lines.append(f"[0:v]trim=start={ka:.3f}:end={kb:.3f},setpts=PTS-STARTPTS[v{idx}];")
        filter_lines.append(f"[0:a]atrim=start={ka:.3f}:end={kb:.3f},asetpts=PTS-STARTPTS[a{idx}];")
        concat_inputs.append(f"[v{idx}][a{idx}]")
    filter_lines.append(f"{''.join(concat_inputs)}concat=n={len(keep_intervals)}:v=1:a=1[outv][outa]")
    filter_str = "".join(filter_lines)
    filter_file = proj / "roughcut.filter.txt"
    filter_file.write_text("\n".join(filter_lines), encoding="utf-8")

    tmp_out = proj / "cut.roughcut.tmp.mp4"
    log_path = proj / "roughcut.ffmpeg.log"
    filter_arg = (
        ["-/filter_complex", str(filter_file)]
        if len(filter_str) > 16000
        else ["-filter_complex", filter_str]
    )
    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(src_video),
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
        str(tmp_out),
    ]
    with open(log_path, "w", encoding="utf-8") as log_f:
        res = subprocess.run(cmd, stdout=log_f, stderr=subprocess.STDOUT, text=True)
    if res.returncode != 0 or not tmp_out.is_file():
        raise RuntimeError(f"文本粗剪 FFmpeg 执行失败，日志: {log_path}")

    shutil.move(str(tmp_out), str(cut_path))
    new_info = probe_video(cut_path)

    # 同步重算 transcript.json / transcript.txt / subtitles.json
    raw_transcript = json.loads(src_tr.read_text(encoding="utf-8"))
    new_tr, new_subs, txt_lines = remap_transcript_and_subtitles(raw_transcript, keep_intervals)
    tr_path.write_text(json.dumps(new_tr, ensure_ascii=False, indent=2), encoding="utf-8")
    (proj / "transcript.txt").write_text("\n".join(txt_lines) + ("\n" if txt_lines else ""), encoding="utf-8")
    sub_path.write_text(json.dumps(new_subs, ensure_ascii=False, indent=2), encoding="utf-8")

    skeleton_path = ""
    try:
        from .speech_sync import build_speech_skeleton

        sk_res = build_speech_skeleton(proj, write=True)
        skeleton_path = str(sk_res.get("skeleton_path") or "")
    except Exception:
        pass

    return {
        "applied": True,
        "original_duration": round(orig_dur, 3),
        "new_duration": round(float(new_info["duration"]), 3),
        "saved_sec": round(max(0.0, orig_dur - float(new_info["duration"])), 3),
        "cuts_applied": len(active_cuts),
        "keep_segments": len(keep_intervals),
        "subtitles_count": len(new_subs),
        "backup_video": str(raw_backup),
        "speech_skeleton_path": skeleton_path,
    }


def restore_roughcut(project_dir: str | Path) -> bool:
    """从 cut_raw.mp4 备份一键恢复文本粗剪前的视频与转写。"""
    proj = Path(project_dir).resolve()
    raw_backup = proj / "cut_raw.mp4"
    if not raw_backup.is_file():
        return False
    shutil.copy2(raw_backup, proj / "cut.mp4")
    if (proj / "transcript_raw.json").is_file():
        shutil.copy2(proj / "transcript_raw.json", proj / "transcript.json")
    if (proj / "subtitles_raw.json").is_file():
        shutil.copy2(proj / "subtitles_raw.json", proj / "subtitles.json")
    return True
