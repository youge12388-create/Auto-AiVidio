"""口播剪辑决策、词锚点时间解析、粗剪接缝校验与头部作者节奏对标模块（Editorial Craft）。

融合 skJack/kelip-edit (MIT) 对小Lin说 / 何同学 / 影视飓风 613 分钟、14,663 个剪辑的量化统计与
Auto-AiVidio（koubo）本地工程栈（transcript.json / subtitles.json / cut.mp4 / roughcut_plan.json /
cut_report.json / storyboard.json），提供四项可执行能力：
1. estimate_words_from_script : 录前按口播稿与实测语速（5.35 汉字/秒）估算逐字时间轴；
2. resolve_edit_plan          : 挂靠词 → 精确帧号（分字插值、人声音量门限修正 Whisper 开口、
                                停顿后 120ms / 句中 0ms 双口径提前量、整屏吸进停顿、
                                停留 ≥1s / 收尾 ≥0.5s / why 语义校验 / 粗剪接缝帧级核查）；
3. check_edit_plan            : 对照 xiaolin / hetongxue / mediastorm / koubo_pip 基准体检
                                （同时兼容 edit_plan.resolved.json 与原生 storyboard.json）；
4. format_editorial_guide     : 按句子类型 / 原语族 / 风格预设的低耗终端速查。
"""

from __future__ import annotations

import bisect
import difflib
import json
import math
import re
import statistics as st
import subprocess
from array import array
from pathlib import Path
from typing import Any

from .config import ROOT_DIR, resolve_ffmpeg_binaries

EDITORIAL_SKILL_DIR = ROOT_DIR / "skills" / "editing-craft"
EDITORIAL_DATA_DIR = EDITORIAL_SKILL_DIR / "data"
EDITORIAL_REF_DIR = EDITORIAL_SKILL_DIR / "references"

_PUNCT_RE = re.compile(r"[\s，,。.、！!？?：:；;“”\"'‘’（）()…\-—《》<>【】\[\]]")
_SENT_END = set("。？！?!")
_SENT_MID = set("，,、；;：:")
_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z'’\-]*|\d+(?:\.\d+)?|[\u4e00-\u9fff]|\S|\s+")
_SECTION_MARKER_RE = re.compile(r"^【?\s*段\s*[\dN一二三四五六七八九十]+[^】]*】?$")

LAYERS = ("base", "overlay", "host", "camera", "sound")
HOST_STATES = ("pip", "side", "hidden")
FRAME_CHANGE_PREFIXES = ("CUT.", "TRN.", "LAY.")
DEFAULT_STYLE = "xiaolin"

_STYLE_ALIASES = {
    "xiaolin": "xiaolin",
    "小lin说": "xiaolin",
    "hetongxue": "hetongxue",
    "何同学": "hetongxue",
    "mediastorm": "mediastorm",
    "影视飓风": "mediastorm",
    "koubo_pip": "koubo_pip",
    "kelip": "kelip",
}


def load_editing_presets() -> dict[str, Any]:
    path = EDITORIAL_DATA_DIR / "presets.json"
    if not path.is_file():
        raise FileNotFoundError(f"找不到剪辑风格基准文件: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_editing_names() -> dict[str, str]:
    path = EDITORIAL_DATA_DIR / "names.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def normalize_style_key(style: str | None) -> str:
    raw = str(style or DEFAULT_STYLE).strip().lower()
    return _STYLE_ALIASES.get(raw, raw)


def _norm_text(s: str | None) -> str:
    return _PUNCT_RE.sub("", s or "").lower()


def _mmss(t: float) -> str:
    t_val = max(0.0, float(t))
    return f"{int(t_val // 60)}:{t_val % 60:05.2f}"


def _bold_anchor(sentence: str, anchor: str) -> str:
    keep = [(i, c.lower()) for i, c in enumerate(sentence) if not _PUNCT_RE.match(c)]
    flat = "".join(c for _, c in keep)
    target = _norm_text(anchor)
    k = flat.find(target) if target else -1
    if not target or k < 0:
        return f"{sentence}（**{anchor}**）" if anchor else sentence
    a = keep[k][0]
    b = keep[k + len(target) - 1][0] + 1
    return f"{sentence[:a]}**{sentence[a:b]}**{sentence[b:]}"


def _token_units(tok: str) -> float:
    if re.fullmatch(r"[A-Za-z][A-Za-z'’\-]*", tok):
        return max(1.0, len(tok) / 3.0)
    if re.fullmatch(r"\d+(?:\.\d+)?", tok):
        return min(len(tok.replace(".", "")), 4) * 0.9
    if re.fullmatch(r"[\u4e00-\u9fff]", tok):
        return 1.0
    return 0.0


def clean_script_lines(script_path: str | Path) -> list[str]:
    """清理口播 Markdown 稿件中的标题、引用、表格、前导配置块与段落标记，保留实际朗读文本。"""
    lines = Path(script_path).read_text(encoding="utf-8").splitlines()
    if any(ln.strip() == "---" for ln in lines):
        idx = [ln.strip() for ln in lines].index("---")
        lines = lines[idx + 1 :]
    out: list[str] = []
    for raw in lines:
        ln = raw.strip()
        if not ln or ln.startswith(("#", ">", "---", "|", "```")) or _SECTION_MARKER_RE.match(ln):
            continue
        ln = re.sub(r"【[^】]*】|\[[^\]]*\]\([^)]*\)|（[^）]*）|\([^)]*\)|[*_`]", "", ln)
        ln = re.sub(r"^(?:[-•*]\s+|\d+[.、)]\s+)", "", ln).strip()
        if ln:
            out.append(ln if ln[-1] in (_SENT_END | _SENT_MID) else ln + "。")
    return out


def split_script_sentences(script_path: str | Path) -> list[str]:
    """按头部字幕行口径（中位 22–26 字）切分口播稿句子。"""
    out: list[str] = []
    full = "".join(clean_script_lines(script_path))
    for seg in re.split(r"(?<=[。！？!?])", full):
        if not _norm_text(seg):
            continue
        if len(_norm_text(seg)) <= 36:
            out.append(seg.strip())
            continue
        buf = ""
        for part in re.split(r"(?<=[，,；;：:])", seg):
            buf += part
            if (len(_norm_text(buf)) >= 22 and part[-1:] in "，,；;：:") or len(_norm_text(buf)) >= 48:
                out.append(buf.strip())
                buf = ""
        if _norm_text(buf):
            out.append(buf.strip())
    return out


def estimate_words_from_script(
    script_path: str | Path,
    *,
    start_text: str | None = None,
    stop_text: str | None = None,
    cps: float = 5.35,
    adlib: float = 1.0,
    out_path: str | Path | None = None,
) -> dict[str, Any]:
    """在尚未录制口播前，按口播稿与语速估算逐字时间轴，提前规划镜头密度与素材清单。"""
    text = "".join(clean_script_lines(script_path))
    if start_text:
        k = text.find(start_text)
        if k < 0:
            raise ValueError(f"稿件中找不到起始片段 --from「{start_text}」")
        text = text[k:]
    if stop_text:
        k = text.find(stop_text)
        if k < 0:
            raise ValueError(f"稿件中找不到结束片段 --to「{stop_text}」")
        text = text[: k + len(stop_text)]
        if text and text[-1] not in _SENT_END:
            text += "。"

    words: list[dict[str, Any]] = []
    t = 0.0
    buf = ""
    u = 0.0

    def flush(pause: float) -> None:
        nonlocal t, buf, u
        if buf.strip() and u > 0:
            d = u / max(0.5, float(cps)) * max(0.2, float(adlib))
            words.append({"word": buf.strip(), "start": round(t, 3), "end": round(t + d, 3)})
            t += d
        elif buf.strip() and words:
            words[-1]["word"] += buf.strip()
        t += pause * max(0.2, float(adlib))
        buf = ""
        u = 0.0

    for tok in _TOKEN_RE.findall(text):
        buf += tok
        u += _token_units(tok)
        if tok in _SENT_END:
            flush(0.25)
        elif tok in _SENT_MID:
            flush(0.10)
        elif u >= 8.0:
            flush(0.0)
    flush(0.0)

    written: str | None = None
    if out_path is not None:
        p = Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(words, ensure_ascii=False, indent=1), encoding="utf-8")
        written = str(p.resolve())

    return {
        "words": words,
        "chunks": len(words),
        "duration": round(t, 2),
        "cps": float(cps),
        "adlib": float(adlib),
        "out_path": written,
    }


def load_words_timeline(
    source_path: str | Path,
    *,
    start: float | None = None,
    end: float | None = None,
) -> list[dict[str, Any]]:
    """统一读取 transcript.json、subtitles.json、words-cut.json 或估算词表。"""
    p = Path(source_path)
    data = json.loads(p.read_text(encoding="utf-8"))
    raw_words: list[dict[str, Any]] = []

    if isinstance(data, dict) and isinstance(data.get("segments"), list):
        for seg in data["segments"]:
            ws = seg.get("words") or []
            if ws:
                raw_words.extend(ws)
            elif str(seg.get("text", "")).strip():
                raw_words.append({
                    "word": str(seg["text"]).strip(),
                    "start": float(seg.get("start", 0.0)),
                    "end": float(seg.get("end", seg.get("start", 0.0))),
                })
    elif isinstance(data, list):
        if data and isinstance(data[0], dict) and isinstance(data[0].get("words"), list):
            for seg in data:
                raw_words.extend(seg.get("words") or [])
        else:
            for item in data:
                if not isinstance(item, dict):
                    continue
                txt = str(item.get("word") if "word" in item else item.get("text", "")).strip()
                if txt:
                    raw_words.append({
                        "word": txt,
                        "start": float(item.get("start", 0.0)),
                        "end": float(item.get("end", item.get("start", 0.0))),
                    })

    out: list[dict[str, Any]] = []
    for w in raw_words:
        txt = str(w.get("word", "")).strip()
        if not txt:
            continue
        ws = float(w["start"])
        we = max(ws, float(w["end"]))
        if (start is None or ws >= start) and (end is None or ws < end):
            out.append({"word": txt, "start": ws, "end": we})
    return out


def detect_speech_pauses(
    audio_path: str | Path,
    *,
    t0: float | None = None,
    t1: float | None = None,
) -> tuple[list[tuple[float, float]], dict[str, float]]:
    """使用自适应双门限 max(p99 - 38 dB, p5 + 6 dB) 检出人声停顿区间 [(start, end)]。"""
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
    x = array("h")
    x.frombytes(raw[: len(raw) // 2 * 2])
    hop, win = 160, 480  # 10 ms hop, 30 ms window
    if len(x) < win:
        return [], {"threshold_db": -99.0, "p99_db": -99.0, "p5_db": -99.0, "silence_share": 0.0}

    try:
        import numpy as np

        a = np.frombuffer(x, dtype=np.int16).astype(np.float32)
        n = max(0, (len(a) - win) // hop + 1)
        idx = np.arange(win)[None, :] + hop * np.arange(n)[:, None]
        db = (10.0 * np.log10((a[idx] ** 2).mean(axis=1) + 1.0)).tolist()
    except ImportError:
        db = [
            10.0 * math.log10(sum(v * v for v in x[i : i + win]) / win + 1.0)
            for i in range(0, len(x) - win + 1, hop)
        ]

    srt = sorted(db)
    p99 = srt[int(len(srt) * 0.99)]
    p5 = srt[int(len(srt) * 0.05)]
    thr = max(p99 - 38.0, p5 + 6.0)
    voiced = [d > thr for d in db]

    # 抹平 < 40 ms 的短噪点与短气口毛刺
    i = 0
    while i < len(voiced):
        j = i
        while j < len(voiced) and voiced[j] == voiced[i]:
            j += 1
        if (j - i) < 4 and 0 < i and j < len(voiced):
            for k in range(i, j):
                voiced[k] = not voiced[i]
        i = j

    runs: list[tuple[float, float]] = []
    start_idx: int | None = None
    for idx_v, is_v in enumerate(voiced + [True]):
        if not is_v and start_idx is None:
            start_idx = idx_v
        elif is_v and start_idx is not None:
            if (idx_v - start_idx) * 0.01 >= 0.06:
                runs.append((round(start_idx * 0.01, 2), round(idx_v * 0.01, 2)))
            start_idx = None

    lo = t0 or 0.0
    hi = t1 if t1 is not None else len(voiced) * 0.01
    span = max(1e-6, hi - lo)
    sil = sum(max(0.0, min(e, hi) - max(s, lo)) for s, e in runs) / span
    return runs, {
        "threshold_db": round(thr, 1),
        "p99_db": round(p99, 1),
        "p5_db": round(p5, 1),
        "silence_share": round(sil, 3),
    }


def fix_whisper_onsets(words: list[dict[str, Any]], runs: list[tuple[float, float]]) -> int:
    """纠正 Whisper 把词的起始时间拉进前方静音停顿的问题，将开口挪回实际发声瞬间。"""
    starts = [s for s, _ in runs]
    fixed = 0
    for w in words:
        j = bisect.bisect_right(starts, w["start"] + 0.08) - 1
        if j < 0:
            continue
        s, e = runs[j]
        inside = s <= w["start"] < e
        wrapped = w["start"] < s <= w["start"] + 0.08 and e < w["end"] - 0.03
        if (inside or wrapped) and e - w["start"] > 0.03:
            w["start"] = min(e, w["end"] - 0.02)
            fixed += 1
    return fixed


def _seams_from_keep_intervals(keep_intervals: list[Any]) -> list[float]:
    seams: list[float] = []
    offset = 0.0
    for idx, seg in enumerate(keep_intervals):
        if not isinstance(seg, (list, tuple)) or len(seg) < 2:
            continue
        dur = max(0.0, float(seg[1]) - float(seg[0]))
        offset += dur
        if idx < len(keep_intervals) - 1 and dur > 0.01:
            seams.append(round(offset, 3))
    return seams


def _map_point_through_keeps(t: float, keep_intervals: list[Any]) -> float | None:
    offset = 0.0
    for seg in keep_intervals:
        if not isinstance(seg, (list, tuple)) or len(seg) < 2:
            continue
        ka, kb = float(seg[0]), float(seg[1])
        if ka + 0.02 <= t <= kb - 0.02:
            return round(offset + (t - ka), 3)
        offset += max(0.0, kb - ka)
    return None


def extract_project_seams(
    project_dir: str | Path | None = None,
    *,
    edl_path: str | Path | None = None,
    w0: float = 0.0,
    w1: float | None = None,
) -> tuple[list[float], list[dict[str, Any]]]:
    """提取粗剪/切静音在最终时间轴上造成的摄像头跳变接缝时刻（兼容 edl.json、roughcut_plan.json、cut_report.json）。"""
    seams_raw: list[float] = []
    inserts: list[dict[str, Any]] = []

    if edl_path is not None and Path(edl_path).is_file():
        edl_data = json.loads(Path(edl_path).read_text(encoding="utf-8"))
        for item in (edl_data.get("edl") or [])[1:]:
            if "out_a" in item:
                seams_raw.append(round(float(item["out_a"]), 3))
        for ins in edl_data.get("inserts") or []:
            t_in = float(ins.get("out_a", 0.0))
            dur = float(ins.get("dur", 0.0))
            if t_in >= w0 and (w1 is None or t_in < w1):
                inserts.append({
                    "name": ins.get("name"),
                    "t": round(t_in, 3),
                    "end": round(t_in + dur, 3),
                    "label": ins.get("label"),
                })
    elif project_dir is not None:
        proj = Path(project_dir).resolve()
        rc_path = proj / "roughcut_plan.json"
        cr_path = proj / "cut_report.json"
        has_rc_applied = rc_path.is_file() and (proj / "cut_raw.mp4").is_file()

        cut_keeps: list[Any] = []
        if cr_path.is_file():
            cr = json.loads(cr_path.read_text(encoding="utf-8"))
            if not cr.get("skipped") and isinstance(cr.get("keep_intervals"), list):
                cut_keeps = cr["keep_intervals"]

        if has_rc_applied:
            rc = json.loads(rc_path.read_text(encoding="utf-8"))
            rc_keeps = rc.get("keep_intervals") or []
            seams_raw.extend(_seams_from_keep_intervals(rc_keeps))
            # 将前置静音切除产生的接缝映射到粗剪后的时间轴
            for s0 in _seams_from_keep_intervals(cut_keeps):
                mapped = _map_point_through_keeps(s0, rc_keeps)
                if mapped is not None:
                    seams_raw.append(mapped)
        elif cut_keeps:
            seams_raw.extend(_seams_from_keep_intervals(cut_keeps))

    # 去重（合并 50ms 内的重复接缝）并按窗口过滤
    dedup: list[float] = []
    for s in sorted(seams_raw):
        if s < w0 + 0.02 or (w1 is not None and s >= w1 - 0.02):
            continue
        if not dedup or s - dedup[-1] > 0.05:
            dedup.append(round(s, 3))
    return dedup, inserts


class WordTimeline:
    """分字级插值时间轴：支持精确短语定位、按稿子对齐分句与句索引反查。"""

    def __init__(self, words: list[dict[str, Any]], script_path: str | Path | None = None):
        self.words = words
        self.chars: list[str] = []
        self.onset: list[float] = []
        self.owner: list[int] = []
        self.first: list[bool] = []
        for idx, w in enumerate(words):
            cs = _norm_text(w["word"])
            n = max(1, len(cs))
            dur = max(0.0, float(w["end"]) - float(w["start"]))
            for k, c in enumerate(cs):
                self.chars.append(c)
                self.onset.append(float(w["start"]) + dur * k / n)
                self.owner.append(idx)
                self.first.append(k == 0)
        self.text = "".join(self.chars)
        self.sentences = self._from_script(script_path) if script_path else self._heuristic_sentences()

    def _heuristic_sentences(self) -> list[tuple[float, float, str]]:
        out: list[tuple[float, float, str]] = []
        start_i = 0
        char_n = 0
        for i, w in enumerate(self.words):
            char_n += len(_norm_text(w["word"]))
            nxt = self.words[i + 1] if i + 1 < len(self.words) else None
            gap = (nxt["start"] - w["end"]) if nxt else 9.0
            if (
                nxt is None
                or w["word"].strip()[-1:] in _SENT_END
                or gap >= 0.60
                or (gap >= 0.25 and char_n >= 10)
                or (gap >= 0.08 and char_n >= 48)
                or char_n >= 60
            ):
                txt = "".join(x["word"] for x in self.words[start_i : i + 1]).strip()
                out.append((self.words[start_i]["start"], w["end"], txt))
                start_i = i + 1
                char_n = 0
        return out

    def _from_script(self, script_path: str | Path) -> list[tuple[float, float, str]]:
        sents = split_script_sentences(script_path)
        flat_s = ""
        owner_s: list[int] = []
        for k, s in enumerate(sents):
            ns = _norm_text(s)
            flat_s += ns
            owner_s.extend([k] * len(ns))
        matched: dict[int, int] = {}
        span: dict[int, tuple[int, int]] = {}
        run: dict[int, int] = {}
        for blk in difflib.SequenceMatcher(None, flat_s, self.text, autojunk=False).get_matching_blocks():
            cur: int | None = None
            n = 0
            for q in range(blk.size):
                matched[blk.a + q] = blk.b + q
                k = owner_s[blk.a + q]
                cur, n = (k, n + 1) if k == cur else (k, 1)
                run[k] = max(run.get(k, 0), n)
        for i, j in matched.items():
            k = owner_s[i]
            lo, hi = span.get(k, (j, j))
            span[k] = (min(lo, j), max(hi, j))
        raw_out: list[tuple[float, float, str]] = []
        for k in sorted(span, key=lambda idx: span[idx][0]):
            lo, hi = span[k]
            if run.get(k, 0) < min(4, len(_norm_text(sents[k]))):
                continue
            raw_out.append((self.onset[lo], self.words[self.owner[hi]]["end"], sents[k]))
        cleaned: list[tuple[float, float, str]] = []
        for a, b, txt in raw_out:
            if cleaned and a < cleaned[-1][1]:
                a = cleaned[-1][1]
            if b > a:
                cleaned.append((a, b, txt))
        return cleaned

    def spoken(self, a: float, b: float) -> str:
        return "".join(w["word"] for w in self.words if a - 0.01 <= w["start"] < b).strip()

    def find(self, phrase: str, after: float = 0.0, before: float | None = None) -> tuple[float, float, int]:
        p = _norm_text(phrase)
        if not p:
            raise KeyError("空挂靠短语")
        k = self.text.find(p)
        while k >= 0:
            t0 = self.onset[k]
            if t0 >= after - 1e-6 and (before is None or t0 < before):
                end_t = self.words[self.owner[k + len(p) - 1]]["end"]
                return t0, end_t, k
            k = self.text.find(p, k + 1)
        raise KeyError(f"找不到挂靠词「{phrase}」(after={after}, before={before})")

    def sentence_of(self, t: float) -> int | None:
        for i, (a, b, _) in enumerate(self.sentences):
            if a - 0.05 <= t <= b:
                return i
        nxt = next((i for i, (a, _, _) in enumerate(self.sentences) if a > t), None)
        if nxt is not None and self.sentences[nxt][0] - t <= 0.30:
            return nxt
        prv = next((i for i in range(len(self.sentences) - 1, -1, -1) if self.sentences[i][1] < t), None)
        if prv is not None and t - self.sentences[prv][1] <= 0.30:
            return prv
        return None


def _presenter_visible_timeline(events: list[dict[str, Any]]) -> list[tuple[float, bool]]:
    out: list[tuple[float, bool]] = []
    base_host = True
    window = False
    times = sorted({float(e["t"]) for e in events if e["layer"] in ("base", "host")})
    for t in times:
        for e in events:
            if float(e["t"]) == t and e["layer"] in ("base", "host"):
                if e["layer"] == "base":
                    base_host = bool(e.get("host"))
                elif e.get("state") in HOST_STATES:
                    window = e["state"] in ("pip", "side")
        out.append((t, base_host or window))
    return out


def resolve_edit_plan(
    plan_path: str | Path,
    *,
    project_dir: str | Path | None = None,
    words_path: str | Path | None = None,
    voice_path: str | Path | None = None,
    script_path: str | Path | None = None,
    edl_path: str | Path | None = None,
    start: float | None = None,
    end: float | None = None,
    out_json: str | Path | None = None,
    out_md: str | Path | None = None,
    skip_missing: bool = False,
    estimated: bool = False,
) -> dict[str, Any]:
    """把挂靠在口播原话上的 edit_plan.json 解析为精确帧号（edit_plan.resolved.json）与审片表（edit_plan.md）。"""
    p_plan = Path(plan_path).resolve()
    plan = json.loads(p_plan.read_text(encoding="utf-8"))
    proj = Path(project_dir).resolve() if project_dir else p_plan.parent

    # 自动发现项目内的逐字时间与人声音频
    resolved_words_path: Path | None = Path(words_path).resolve() if words_path else None
    if resolved_words_path is None:
        for cand in ("transcript.json", "words-cut.json", "words_estimated.json", "subtitles.json"):
            fp = proj / cand
            if fp.is_file():
                resolved_words_path = fp
                break
    if resolved_words_path is None or not resolved_words_path.is_file():
        raise FileNotFoundError(f"找不到逐字时间文件（尝试了 transcript.json / words-cut.json / subtitles.json，目录: {proj}）")

    resolved_voice_path: Path | None = Path(voice_path).resolve() if voice_path else None
    if resolved_voice_path is None and not estimated:
        for cand in ("voice-cut.wav", "voice.wav", "cut.mp4", "input.mp4"):
            fp = proj / cand
            if fp.is_file():
                resolved_voice_path = fp
                break

    presets = load_editing_presets()
    names = load_editing_names()
    style = normalize_style_key(plan.get("style"))
    ref = presets.get(style) or presets[DEFAULT_STYLE]
    fps = int(plan.get("fps", 30))
    lead_pause_ms = float(plan.get("lead_pause_ms", ref["timing"]["lead_pause_ms"]["median"]))
    lead_speech_ms = float(plan.get("lead_speech_ms", max(0, ref["timing"]["lead_speech_ms"]["median"])))
    hold_default = float(plan.get("overlay_hold_s") or ref["holds"]["overlay_hold_median_s"])

    words = load_words_timeline(resolved_words_path, start=start, end=end)
    if not words:
        raise ValueError("指定时间段内没有任何词，无法解析剪辑计划。")

    w0 = float(start) if start is not None else 0.0
    w1 = float(end) if end is not None else round(words[-1]["end"] + 0.5, 3)
    duration = max(0.01, w1 - w0)

    warnings: list[str] = []
    runs: list[tuple[float, float]] = []
    gstat: dict[str, float] = {}
    if resolved_voice_path is not None and resolved_voice_path.is_file():
        try:
            runs, gstat = detect_speech_pauses(resolved_voice_path, t0=w0, t1=w1)
            if gstat.get("silence_share", 0.0) < 0.03:
                warnings.append(
                    f"停顿检测静音占比仅 {gstat['silence_share']:.1%}（门限 {gstat['threshold_db']} dB）："
                    "录音底噪偏高或已过度压限，「停顿后提前 120ms」与「吸进停顿」可能偏不准。"
                )
        except Exception as exc:
            warnings.append(f"人声停顿能量门限检测跳过 ({exc})，已退回纯词间隙估算停顿。")

    fixed = fix_whisper_onsets(words, runs) if runs else 0
    tl = WordTimeline(words, script_path=script_path)
    pause_ends = sorted(e for s, e in runs if e - s >= 0.12)
    any_ends = sorted(e for _, e in runs)

    def _in_pause(t_val: float) -> bool:
        return any(s <= t_val < e for s, e in runs)

    def _is_pause_initial(onset: float, k_idx: int) -> bool:
        if runs:
            j = bisect.bisect_right(pause_ends, onset + 0.03) - 1
            return j >= 0 and onset - pause_ends[j] <= 0.12
        if not tl.first[k_idx]:
            return False
        owner_i = tl.owner[k_idx]
        return owner_i == 0 or (words[owner_i]["start"] - words[owner_i - 1]["end"]) >= 0.20

    events: list[dict[str, Any]] = []
    errors: list[str] = []
    later: list[dict[str, Any]] = []

    for idx, ev in enumerate(plan.get("events") or []):
        e = dict(ev)
        e.setdefault("id", f"e{idx + 1:03d}")
        e.setdefault("layer", "base")
        if e["layer"] not in LAYERS:
            errors.append(f"{e['id']}: layer 只能是 {LAYERS}")
            continue
        if e["layer"] == "base":
            prim = str(e.get("prim") or "CUT.HARD")
            if not prim.startswith(FRAME_CHANGE_PREFIXES):
                e["content"] = [prim] + [x for x in (e.get("content") or []) if x != prim]
                prim = "CUT.HARD"
            e["prim"] = prim
        if e["layer"] == "host" and e.get("state") not in HOST_STATES:
            warnings.append(f"{e['id']}: host 层的 state 只能是 {HOST_STATES}（主讲整屏请用 base 层 host: true）")
        if e.get("with"):
            later.append(e)
            continue

        if "at_time" in e:
            onset = float(e["at_time"])
            word_end = onset
            k_pos: int | None = None
            e["pause_initial"] = False
            e["snapped"] = False
            e.setdefault("lead_ms", 0)
            t_cut = onset - float(e["lead_ms"]) / 1000.0
        else:
            try:
                onset, word_end, k_pos = tl.find(str(e.get("at", "")), float(e.get("after", 0.0)), e.get("before"))
            except KeyError as err:
                errors.append(f"{e['id']}: {err}")
                continue
            e["pause_initial"] = _is_pause_initial(onset, k_pos)
            e["snapped"] = False
            cut_anchor = onset
            if (
                e["layer"] in ("base", "host")
                and e.get("snap", True)
                and not e["pause_initial"]
                and any_ends
                and "lead_ms" not in e
            ):
                j = bisect.bisect_right(any_ends, onset) - 1
                if j >= 0 and onset - any_ends[j] <= 0.35:
                    e["snapped"] = True
                    cut_anchor = any_ends[j]
            e.setdefault("lead_ms", lead_pause_ms if (e["pause_initial"] or e["snapped"]) else lead_speech_ms)
            t_cut = cut_anchor - float(e["lead_ms"]) / 1000.0

        t_cut = max(w0, t_cut)
        frame_no = round(t_cut * fps)
        e["frame"] = frame_no
        e["t"] = round(frame_no / fps, 3)
        e["word_onset"] = round(onset, 3)
        e["word_end"] = round(word_end, 3)
        e["in_pause"] = _in_pause(e["t"]) if runs else None
        sent_idx = tl.sentence_of(onset) if k_pos is not None else None
        e["sentence"] = sent_idx
        if sent_idx is not None:
            sa, sb, stext = tl.sentences[sent_idx]
            e["sentence_text"] = tl.spoken(sa, sb) or stext
            if script_path:
                e["script_text"] = stext
        else:
            e["sentence_text"] = tl.spoken(onset - 1.5, onset + 1.5) if k_pos is not None else None
        events.append(e)

    by_id = {e["id"]: e for e in events}
    for e in later:
        ref_ev = by_id.get(e["with"])
        if ref_ev is None:
            errors.append(f"{e['id']}: with 指向的 {e['with']} 不存在或未命中口播")
            continue
        t_with = float(ref_ev["t"]) + float(e.get("offset_ms", 0)) / 1000.0
        frame_no = round(t_with * fps)
        e.update({
            "frame": frame_no,
            "t": round(frame_no / fps, 3),
            "word_onset": ref_ev["word_onset"],
            "word_end": ref_ev["word_end"],
            "pause_initial": ref_ev["pause_initial"],
            "snapped": ref_ev["snapped"],
            "in_pause": ref_ev["in_pause"],
            "lead_ms": None,
            "sentence": ref_ev["sentence"],
            "sentence_text": ref_ev["sentence_text"],
        })
        events.append(e)

    if errors:
        msg = f"{len(errors)} 个事件未对上口播（at 请照 transcript.json 原字面抄写，或微调 after/before）"
        if not skip_missing:
            raise ValueError(msg + "：\n" + "\n".join(errors))
        warnings.append(msg + "，已跳过：" + "；".join(errors))

    outside = [e["id"] for e in events if not (w0 - 1e-6 <= float(e["t"]) < w1)]
    if outside:
        warnings.append(f"{len(outside)} 个事件落在规划窗口 {_mmss(w0)}–{_mmss(w1)} 之外已剔除：{'、'.join(outside[:10])}")
        out_set = set(outside)
        events = [e for e in events if e["id"] not in out_set]

    events.sort(key=lambda e: (float(e["t"]), LAYERS.index(e["layer"])))
    base = [e for e in events if e["layer"] == "base"]
    if base and 0 < float(base[0]["t"]) - w0 <= 0.30:
        base[0]["t"] = round(w0, 3)
        base[0]["frame"] = round(w0 * fps)

    for cur, nxt in zip(base, base[1:] + [None]):
        cur["end"] = nxt["t"] if nxt else round(w1, 3)

    for e in events:
        if e["layer"] == "overlay":
            nxt_t = next((float(b["t"]) for b in base if float(b["t"]) > float(e["t"]) + 1e-6), w1)
            until = e.get("until")
            if until == "cut":
                end_t = nxt_t
            elif until:
                u_obj = until if isinstance(until, dict) else {"at": str(until)}
                u_onset, _, _ = tl.find(
                    str(u_obj["at"]),
                    float(u_obj.get("after", e["word_onset"])),
                    u_obj.get("before"),
                )
                end_t = u_onset - lead_speech_ms / 1000.0
            elif e.get("hold"):
                end_t = float(e["t"]) + float(e["hold"])
            else:
                end_t = min(nxt_t, float(e["t"]) + hold_default)
            e["end"] = round(min(end_t, nxt_t) if not e.get("keep_over_cut") else min(end_t, w1), 3)
        elif e["layer"] == "camera":
            e["end"] = round(float(e["t"]) + float(e.get("dur", 0.8)), 3)
        elif e["layer"] in ("host", "sound"):
            e["end"] = None
        if e.get("end") is not None:
            e["end_frame"] = round(float(e["end"]) * fps)

    # 规则审计：短镜头 / 字图停留 ≥1s / 同层拥挤 / 收尾 ≥0.5s / why 语义校验 / 粗剪接缝
    for x in base:
        d = float(x["end"]) - float(x["t"])
        if d < 0.40 and not x.get("montage"):
            warnings.append(f"{x['id']} {_mmss(x['t'])}「{x.get('at', '')}」：镜头仅 {d:.2f}s（快切蒙太奇请标 montage: true）")
        elif d < 1.00 and (x.get("has_text") or any(str(c).startswith("TXT.") for c in (x.get("content") or []))):
            warnings.append(f"{x['id']} {_mmss(x['t'])}「{x.get('at', '')}」：含阅读文字但仅停 {d:.2f}s（须 ≥1.0s）")

    for e in events:
        if e["layer"] == "overlay" and float(e["end"]) - float(e["t"]) < 1.00:
            warnings.append(f"{e['id']} {_mmss(e['t'])}「{e.get('at', '')}」：叠字/图仅停 {float(e['end']) - float(e['t']):.2f}s（头部作者 91–93% ≥1.0s）")

    for layer_name in ("base", "overlay"):
        layer_evs = [e for e in events if e["layer"] == layer_name]
        for x, y in zip(layer_evs, layer_evs[1:]):
            gap = float(y["t"]) - float(x["t"])
            if 0 < gap < 0.50 and not (x.get("montage") or y.get("montage")):
                warnings.append(f"{x['id']}→{y['id']} {_mmss(x['t'])}：{layer_name} 层两次变化仅隔 {gap:.2f}s")

    for act in [e for e in events if e["layer"] in ("camera", "overlay")]:
        nb = next((b for b in base if float(b["t"]) > float(act["t"])), None)
        if nb and 0 < float(nb["t"]) - float(act["t"]) < 0.50:
            warnings.append(f"{act['id']} {_mmss(act['t'])}：动作后 {float(nb['t']) - float(act['t']):.2f}s 即切镜（{nb['id']}），最后动作离下一刀须 ≥0.5s")

    semantic_keywords = {v for k, v in names.items() if k.startswith(("M.", "NEED.", "WT."))} | {
        "数据句", "开场", "开头", "收尾", "铺垫", "过渡", "回主讲", "切回", "插播", "接缝",
        "音效", "点题", "提问", "反问", "数字", "人名", "地名", "产品", "破立", "反转", "留白",
    }
    thin_why = [
        e["id"]
        for e in events
        if e["layer"] != "sound"
        and not e.get("with")
        and not any(kw in str(e.get("why") or "") for kw in semantic_keywords)
    ]
    if thin_why:
        warnings.append(
            f"{len(thin_why)} 个事件的 why 缺少句子语义依据（数据/定义/列举/转折/设问/例证…）："
            f"{'、'.join(thin_why[:12])}{' 等' if len(thin_why) > 12 else ''}，避免为剪而剪。"
        )

    seams, inserts = extract_project_seams(proj, edl_path=edl_path, w0=w0, w1=w1)
    if seams:
        vis = _presenter_visible_timeline(events)
        vis_times = [t_v for t_v, _ in vis]
        for s_t in seams:
            k_vis = bisect.bisect_right(vis_times, s_t) - 1
            visible = vis[k_vis][1] if k_vis >= 0 else True
            s_frame = round(s_t * fps)
            covered = any(
                round(float(e["t"]) * fps) == s_frame
                for e in events
                if e["layer"] in ("base", "host", "camera")
            )
            near = [
                e["id"]
                for e in events
                if e["layer"] in ("base", "host", "camera")
                and round(float(e["t"]) * fps) != s_frame
                and abs(float(e["t"]) - s_t) <= 0.30
            ]
            if visible and not covered:
                hint = (
                    f"{'、'.join(near)} 离接缝差几帧，改用 \"at_time\": {s_t} 精准对齐该帧"
                    if near
                    else f"在该帧用 \"at_time\": {s_t} 放换素材 / CUT.SCALE(zoom 1.14) / 隐人像盖住跳帧"
                )
                warnings.append(f"粗剪接缝 {_mmss(s_t)}（第 {s_frame} 帧）主讲人在画面上易露跳帧：{hint}")

    no_edit_resolved: list[dict[str, Any]] = []
    for item in plan.get("no_edit") or []:
        try:
            nt, _, _ = tl.find(str(item.get("at", "")), float(item.get("after", 0.0)), item.get("before"))
            no_edit_resolved.append({**item, "t": round(nt, 3)})
        except KeyError as err:
            warnings.append(f"no_edit 未命中：{err}")

    resolved_payload: dict[str, Any] = {
        "style": style,
        "fps": fps,
        "estimated": bool(estimated),
        "no_edit": no_edit_resolved,
        "lead_pause_ms": lead_pause_ms,
        "lead_speech_ms": lead_speech_ms,
        "window": [round(w0, 3), round(w1, 3)],
        "duration": round(duration, 3),
        "onsets_fixed": fixed,
        "silent_runs": len([r for r in runs if r[1] > w0 and r[0] < w1]),
        "gate": gstat,
        "sentences": len(tl.sentences),
        "sentence_split": "script" if script_path else "pauses",
        "seams": seams,
        "inserts": inserts,
        "events": events,
        "warnings": warnings,
    }

    dst_json = Path(out_json) if out_json else p_plan.with_suffix(".resolved.json")
    dst_json.write_text(json.dumps(resolved_payload, ensure_ascii=False, indent=1), encoding="utf-8")

    # 生成可读审片表 edit_plan.md
    zh = lambda key: names.get(str(key), str(key or ""))
    n_edit = sum(1 for e in events if e["layer"] != "sound")
    n_sound = len(events) - n_edit
    if estimated:
        src_note = "**当前时间为录前估算**；实录粗剪后替换 `transcript.json` + `cut.mp4` 重跑 `editplan resolve` 即可自动对齐。"
    elif runs:
        src_note = f"人声能量门限已修正 {fixed} 个词的开口（门限 {gstat.get('threshold_db')} dB，静音占 {gstat.get('silence_share', 0.0):.0%}）。"
    else:
        src_note = "未使用人声音频做停顿检测；停顿后提前量按词间隙估算。"

    md_lines = [
        f"# 词锚点剪辑计划（{ref['name']}，{fps} fps；停顿后早 {lead_pause_ms:.0f}ms / 句中早 {lead_speech_ms:.0f}ms）",
        "",
        f"{_mmss(w0)}–{_mmss(w1)}：{n_edit} 个剪辑" + (f" + {n_sound} 个音效" if n_sound else "")
        + f"，{len(tl.sentences)} 句（{'按稿子分句' if script_path else '按停顿分句'}）。{src_note}",
        "",
    ]
    if no_edit_resolved:
        md_lines += ["**故意不剪的留白句（`no_edit`）**", ""]
        md_lines += [f"- {_mmss(x['t'])}「{x['at']}」：{x.get('why', '')}" for x in no_edit_resolved] + [""]
    if warnings:
        md_lines += ["**待处理核查提示**", ""] + [f"- {w}" for w in warnings] + [""]

    md_lines += [
        "| ID | 时间 | 到 | 帧 | 层 | 口播（加粗为挂靠词） | 画面 / Koubo 原语 | 手法 | 素材 | 为什么 |",
        "| :---: | :---: | :---: | :---: | :---: | :--- | :--- | :--- | :--- | :--- |",
    ]
    for e in events:
        stxt = str(e.get("sentence_text") or "")
        if e.get("with"):
            shown = f"（跟 {e['with']}）"
        elif "at_time" in e:
            shown = f"（{_mmss(e['t'])} 帧对齐 / 无口播）"
        else:
            shown = _bold_anchor(stxt, str(e.get("at", "")))
        asset = e.get("asset") or {}
        a_txt = "、".join(x for x in (zh(asset.get("make")), zh(asset.get("producible"))) if x)
        how = zh(e.get("prim")) + ("：" + "、".join(zh(c) for c in (e.get("content") or [])) if e.get("content") else "")
        if e["layer"] == "host":
            how += f"（{e.get('state', '')}）"
        tpl_tag = f"`{e['template']}` · " if e.get("template") else ""
        show_cell = (tpl_tag + str(e.get("show", ""))).replace("|", "\\|")
        till = _mmss(e["end"]) if e.get("end") is not None else ("下次变化" if e["layer"] == "host" else "")
        md_lines.append(
            f"| {e['id']} | {_mmss(e['t'])} | {till} | {e['frame']} | {e['layer']} | "
            f"{shown.replace('|', '\\|')} | {show_cell} | {how.replace('|', '\\|')} | "
            f"{a_txt.replace('|', '\\|')} | {str(e.get('why', '')).replace('|', '\\|')} |"
        )

    dst_md = Path(out_md) if out_md else dst_json.with_name(dst_json.name.replace(".resolved.json", "") + ".md")
    dst_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    return {
        **resolved_payload,
        "resolved_json_path": str(dst_json.resolve()),
        "plan_md_path": str(dst_md.resolve()),
        "edit_count": n_edit,
        "sound_count": n_sound,
    }


def _storyboard_to_resolved_view(
    storyboard_path: Path,
    project_dir: Path,
    style_override: str | None = None,
) -> dict[str, Any]:
    """将原生 Auto-AiVidio storyboard.json 折算为与 edit_plan.resolved.json 同口径的剪辑事件视图，供直接对标体检。"""
    sb = json.loads(storyboard_path.read_text(encoding="utf-8"))
    meta = sb.get("meta") or {}
    style = normalize_style_key(style_override or meta.get("editing_style") or DEFAULT_STYLE)
    scenes = sorted(sb.get("scenes") or [], key=lambda x: float(x.get("start", 0.0)))
    media_clips = sorted(sb.get("media_clips") or [], key=lambda x: float(x.get("start", 0.0)))
    person_kfs = sorted(sb.get("person") or [], key=lambda x: float(x.get("t", 0.0)))
    no_presenter = bool(meta.get("no_presenter", False))

    sub_path = project_dir / "subtitles.json"
    subtitles = json.loads(sub_path.read_text(encoding="utf-8")) if sub_path.is_file() else []

    max_scene_end = max((float(s.get("end", 0.0)) for s in scenes), default=0.0)
    max_sub_end = max((float(s.get("end", 0.0)) for s in subtitles), default=0.0)
    max_clip_end = max((float(c.get("end", 0.0)) for c in media_clips), default=0.0)
    duration = max(1.0, max_scene_end, max_sub_end, max_clip_end)

    def _person_mode_at(t: float) -> str:
        if no_presenter or not person_kfs:
            return "hidden"
        cur = person_kfs[0]
        for kf in person_kfs:
            if t >= float(kf.get("t", 0.0)) - 0.05:
                cur = kf
            else:
                break
        return str(cur.get("mode", "full"))

    def _sentence_index_at(t: float) -> int | None:
        for i, s in enumerate(subtitles):
            if float(s.get("start", 0.0)) - 0.15 <= t <= float(s.get("end", 0.0)) + 0.15:
                return i
        return None

    events: list[dict[str, Any]] = []
    warnings: list[str] = []
    eid = 1

    # 1. scenes -> base 事件 + 内部时间锚点（beats / reveal_at / clicks / steps）-> overlay 事件
    presenter_only_tpls = {"", "none", "person_callout", "floating_wing_badges"}
    high_energy_tpls = {"kinetic_typo_stomp", "glitch_cyber_alert", "danmaku_barrage_storm", "stamp_verdict_seal"}

    for sc in scenes:
        st_t = float(sc.get("start", 0.0))
        ed_t = float(sc.get("end", st_t))
        mid_t = (st_t + ed_t) * 0.5
        tpl = str(sc.get("template", ""))
        tr = sc.get("enter_transition")
        tr_kind = tr.get("kind", "") if isinstance(tr, dict) else (str(tr) if isinstance(tr, str) else "")
        has_trn = bool(tr_kind and tr_kind.lower() not in ("none", "hard", "cut"))
        has_media = any(
            float(c.get("start", 0.0)) < ed_t - 0.15
            and float(c.get("end", 0.0)) > st_t + 0.15
            and str(c.get("layout", "auto")) != "ambient_bg"
            for c in media_clips
        )
        pmode = _person_mode_at(mid_t)
        is_host_full = (not no_presenter) and pmode == "full" and (not has_media) and (tpl in presenter_only_tpls)
        energy = "high" if tpl in high_energy_tpls else ("mid" if has_trn else "low")
        make_code = "MK.STOCK" if has_media else "MK.MOTION"

        events.append({
            "id": f"s{eid:03d}",
            "layer": "base",
            "t": round(st_t, 3),
            "end": round(ed_t, 3),
            "host": is_host_full,
            "prim": f"TRN.{tr_kind.upper()}" if has_trn else "CUT.HARD",
            "energy": energy,
            "sentence": _sentence_index_at(st_t),
            "in_pause": None,
            "asset": None if is_host_full else {"make": make_code},
            "template": tpl,
        })
        eid += 1

        # 场景内部渐进揭示锚点计为 overlay
        data = sc.get("data") if isinstance(sc.get("data"), dict) else {}
        anchor_times: list[float] = []
        for key in ("beats", "reveal_at", "active_at", "clicks", "rows_at", "steps"):
            val = data.get(key)
            if isinstance(val, list):
                for item in val:
                    if isinstance(item, (int, float)):
                        anchor_times.append(float(item))
                    elif isinstance(item, dict) and isinstance(item.get("at"), (int, float)):
                        anchor_times.append(float(item["at"]))
        for cue in sc.get("speech_cues") or []:
            if not isinstance(cue, dict):
                continue
            if isinstance(cue.get("t"), (int, float)) and not isinstance(cue.get("t"), bool):
                anchor_times.append(float(cue["t"]))
            elif isinstance(cue.get("local_t"), (int, float)) and not isinstance(cue.get("local_t"), bool):
                anchor_times.append(st_t + float(cue["local_t"]))
        for t_a in sorted({round(x, 3) for x in anchor_times if st_t + 0.15 < x < ed_t - 0.05}):
            events.append({
                "id": f"o{eid:03d}",
                "layer": "overlay",
                "t": t_a,
                "end": round(ed_t, 3),
                "prim": "GFX.BUILD",
                "energy": "low",
                "sentence": _sentence_index_at(t_a),
                "in_pause": None,
            })
            eid += 1

        if (
            ed_t - st_t < 1.0
            and not bool(sc.get("montage", False))
            and not bool(sc.get("no_edit", False))
        ):
            tpl_lbl = tpl or str(sc.get("id") or sc.get("renderer") or "free_canvas")
            warnings.append(f"scene {st_t:.2f}-{ed_t:.2f}s ({tpl_lbl}) 时长仅 {ed_t - st_t:.2f}s（含字/图建议 ≥ 1.0s）")

    # 2. person 关键帧 -> host / camera 事件
    prev_zoom = 1.0
    for kf in person_kfs:
        t_k = round(float(kf.get("t", 0.0)), 3)
        mode = str(kf.get("mode", "full"))
        zoom = float(kf.get("zoom", 1.0))
        if mode in ("pip", "panel", "hidden"):
            state = "side" if mode == "panel" else mode
            events.append({
                "id": f"h{eid:03d}",
                "layer": "host",
                "t": t_k,
                "end": None,
                "state": state,
                "prim": "LAY.PIP",
                "energy": "low",
                "sentence": _sentence_index_at(t_k),
                "in_pause": None,
            })
            eid += 1
        if abs(zoom - prev_zoom) >= 0.05:
            events.append({
                "id": f"c{eid:03d}",
                "layer": "camera",
                "t": t_k,
                "end": round(t_k + 0.4, 3),
                "prim": "CUT.SCALE",
                "energy": "mid",
                "sentence": _sentence_index_at(t_k),
                "in_pause": None,
            })
            eid += 1
        prev_zoom = zoom

    # 3. 粗剪接缝覆盖检查
    seams, _ = extract_project_seams(project_dir, w0=0.0, w1=duration)
    if seams and not no_presenter:
        cut_times = sorted(
            {round(float(s.get("start", 0.0)), 3) for s in scenes}
            | {round(float(c.get("start", 0.0)), 3) for c in media_clips}
            | {round(float(k.get("t", 0.0)), 3) for k in person_kfs}
        )
        for s_t in seams:
            if _person_mode_at(s_t) != "hidden":
                covered = any(abs(ct - s_t) <= 0.08 for ct in cut_times)
                if not covered:
                    warnings.append(f"粗剪接缝 {_mmss(s_t)} 主讲人可见且附近无切镜/景别突变掩盖，可能露跳帧")

    events.sort(key=lambda e: (float(e["t"]), LAYERS.index(e["layer"])))
    return {
        "style": style,
        "fps": 30,
        "no_presenter": no_presenter,
        "window": [0.0, round(duration, 3)],
        "duration": round(duration, 3),
        "sentences": len(subtitles),
        "sentence_split": "subtitles" if subtitles else "none",
        "gate": {},
        "seams": seams,
        "events": events,
        "warnings": warnings,
        "source_kind": "storyboard",
    }


def check_edit_plan(
    target_path: str | Path,
    *,
    style: str | None = None,
    project_dir: str | Path | None = None,
) -> dict[str, Any]:
    """对照 xiaolin / hetongxue / mediastorm / koubo_pip 头部作者基准体检剪辑计划或 storyboard.json。"""
    tp = Path(target_path).resolve()
    if tp.is_dir():
        proj = tp
        cand_sb = proj / "storyboard.json"
        cand_resolved = proj / "edit_plan.resolved.json"
        if cand_sb.is_file():
            resolved = _storyboard_to_resolved_view(cand_sb, proj, style_override=style)
        elif cand_resolved.is_file():
            resolved = json.loads(cand_resolved.read_text(encoding="utf-8"))
            resolved.setdefault("source_kind", "resolved_plan")
        else:
            raise FileNotFoundError(f"项目目录中未找到 storyboard.json 或 edit_plan.resolved.json: {proj}")
    elif tp.name == "storyboard.json":
        proj = Path(project_dir).resolve() if project_dir else tp.parent
        resolved = _storyboard_to_resolved_view(tp, proj, style_override=style)
    else:
        resolved = json.loads(tp.read_text(encoding="utf-8"))
        resolved.setdefault("source_kind", "resolved_plan")

    presets = load_editing_presets()
    style_key = normalize_style_key(style or resolved.get("style"))
    if style_key not in presets:
        raise ValueError(f"未知剪辑风格预设 '{style_key}'，可选: {', '.join(presets.keys())}")
    ref = presets[style_key]
    own = ref.get("own_rules") or {}

    ev = resolved.get("events") or []
    duration = max(1.0, float(resolved.get("duration") or 1.0))
    mins = duration / 60.0
    base = [e for e in ev if e["layer"] == "base"]
    ovl = [e for e in ev if e["layer"] == "overlay"]
    edits = [e for e in ev if e["layer"] in ("base", "overlay", "host", "camera")]

    moment = lambda t_val: round(float(t_val) * 20.0) / 20.0
    times = sorted({moment(e["t"]) for e in edits})
    frame_moments = {moment(e["t"]) for e in ev if e["layer"] in ("base", "host")}
    gaps = [b - a for a, b in zip(times, times[1:])]
    ovl_alone = [e for e in ovl if moment(e["t"]) not in frame_moments]
    band = lambda key, lo, hi: tuple((ref.get("bands") or {}).get(key, (lo, hi)))
    asset_shots = [e for e in base if not e.get("host")]

    # 统计主讲人离开与留小窗比例
    away: list[float] = []
    away_start: float | None = None
    base_host = True
    window = False
    win_at_assets: list[bool] = []
    for t_val in sorted({float(e["t"]) for e in ev if e["layer"] in ("base", "host")}):
        now = [e for e in ev if float(e["t"]) == t_val and e["layer"] in ("base", "host")]
        for e in now:
            if e["layer"] == "base":
                base_host = bool(e.get("host"))
            elif e.get("state") in HOST_STATES:
                window = e["state"] in ("pip", "side")
        if any(e["layer"] == "base" and not e.get("host") for e in now):
            win_at_assets.append(window)
        visible = base_host or window
        if not visible and away_start is None:
            away_start = t_val
        elif visible and away_start is not None:
            away.append(t_val - away_start)
            away_start = None
    if away_start is not None:
        win_end = float((resolved.get("window") or [0.0, duration])[1])
        away.append(max(0.0, win_end - away_start))

    sents_hit = {e["sentence"] for e in edits if e.get("sentence") is not None}
    trans = [e for e in base if str(e.get("prim", "")).startswith("TRN.")]
    energies = [str(e.get("energy", "low")) for e in edits]
    holds = [float(e["end"]) - float(e["t"]) for e in ovl if e.get("end") is not None]
    in_pause = [bool(e["in_pause"]) for e in base if e.get("in_pause") is not None]

    rows: list[dict[str, Any]] = []

    def add_row(
        label: str,
        plan_val: float | None,
        target_val: float | None,
        lo: float = 0.65,
        hi: float = 1.35,
        fmt: str = "{:.1f}",
        note: str = "",
    ) -> None:
        if plan_val is None or target_val in (None, 0):
            status = "—"
        else:
            ratio = plan_val / target_val
            status = "偏少" if ratio < lo else ("偏多" if ratio > hi else "正常")
        rows.append({
            "measure": label,
            "plan": None if plan_val is None else round(plan_val, 3),
            "ref": target_val,
            "status": status,
            "note": note,
            "plan_txt": "—" if plan_val is None else fmt.format(plan_val),
            "ref_txt": "—" if target_val is None else fmt.format(target_val),
        })

    pct = "{:.0%}"
    add_row("每分钟剪辑（同刻合算 1 刀）", len(times) / mins, ref["rhythm"]["events_per_min"])
    add_row("每分钟换镜头 / 换版式", len(frame_moments) / mins, ref["rhythm"]["cuts_per_min"])
    add_row(
        "每分钟独立叠字叠图",
        len(ovl_alone) / mins,
        ref["rhythm"]["overlays_per_min"],
        0.5,
        1.8,
        note="仅计不换整屏时新增的字/图",
    )
    add_row(
        "相邻剪辑间隔中位（秒）",
        st.median(gaps) if gaps else None,
        ref["rhythm"]["interval_median_s"],
        *band("interval_median_s", 0.65, 1.35),
        note=own.get("interval_median_s", ""),
    )
    sent_count = int(resolved.get("sentences") or 0)
    add_row(
        "有剪辑的句子占比",
        (len(sents_hit) / sent_count) if sent_count > 0 else None,
        ref["sentences"]["all_edited"],
        0.75,
        1.25,
        pct,
        "项目暂无 subtitles.json，跳过句级覆盖比对" if sent_count == 0 else "",
    )

    sil = (resolved.get("gate") or {}).get("silence_share")
    if in_pause and sil:
        lift = st.mean(in_pause) / sil
        ref_lift = ref["timing"]["cuts_in_pause"] / ref["timing"]["speech_silence_share"]
        rows.append({
            "measure": "整屏切落进停顿（相对随机倍数）",
            "plan": round(lift, 2),
            "ref": round(ref_lift, 2),
            "status": "偏少" if lift < 1.5 else ("偏多" if lift > 4.5 else "正常"),
            "note": f"落入停顿 {st.mean(in_pause):.0%}，录音静音 {sil:.0%}（头部 1.8–3.4×）",
            "plan_txt": f"{lift:.1f}×",
            "ref_txt": f"{ref_lift:.1f}×",
        })

    add_row("叠字/图停留中位（秒）", st.median(holds) if holds else None, ref["holds"]["overlay_hold_median_s"], 0.5, 2.0)
    add_row(
        "叠字/图停留 ≥1 秒占比",
        (sum(h >= 1.0 for h in holds) / len(holds)) if holds else None,
        ref["holds"]["overlay_hold_ge_1s"],
        0.95,
        1.2,
        pct,
    )
    add_row("换镜头带可见转场", len(trans) / max(1, len(base)), max(ref["style"]["transition_share"], 0.02), 0.0, 2.0, pct)
    add_row("高能量冲击动作占比", energies.count("high") / max(1, len(energies)), max(ref["style"]["energy"]["high"], 0.01), 0.0, 2.0, pct)

    if base:
        no_pres = bool(resolved.get("no_presenter", False))
        shot_time = sum(max(0.0, float(e.get("end", e["t"])) - float(e["t"])) for e in asset_shots)
        add_row(
            "非主讲画面占片长",
            None if no_pres else (shot_time / duration),
            ref["assets"]["runtime_share"],
            0.7,
            1.3,
            pct,
            "纯配音无出镜模式跳过" if no_pres else own.get("runtime_share", ""),
        )
        add_row(
            "非主讲镜头中位时长（秒）",
            st.median(max(0.0, float(e.get("end", e["t"])) - float(e["t"])) for e in asset_shots) if asset_shots else None,
            ref["assets"]["shot_median_s"],
            *band("shot_median_s", 0.6, 1.6),
            note=own.get("shot_median_s", ""),
        )
        add_row(
            "主讲离开画面中位（秒）",
            None if no_pres else (st.median(away) if away else None),
            ref["host"]["absence_median_s"],
            0.5,
            2.0,
            note="纯配音无出镜模式跳过" if no_pres else own.get("absence_median_s", ""),
        )
        add_row(
            "放素材时留主讲小窗/侧舱",
            None if no_pres else ((sum(win_at_assets) / len(win_at_assets)) if win_at_assets else None),
            ref["host"]["pip_during_footage"] or None,
            0.5,
            1.6,
            pct,
            "纯配音无出镜模式跳过" if no_pres else own.get("pip_during_footage", "参照作者基本不留小窗" if not ref["host"]["pip_during_footage"] else ""),
        )

    header = (
        f"对照基准：{ref['name']}（{ref['videos']} 条 {ref['minutes']} 分钟） | "
        f"来源：{resolved.get('source_kind')} | 计划：{len(edits)} 个事件 / {mins:.2f} 分钟"
    )
    lines = [header]
    for r in rows:
        extra = f"  [{r['note']}]" if r.get("note") else ""
        lines.append(f"  - {r['measure']}: 计划 {r['plan_txt']:>6} | 参照 {r['ref_txt']:>6} | {r['status']}{extra}")
    warns = list(resolved.get("warnings") or [])
    if warns:
        lines.append(f"  * 附加规则提醒 ({len(warns)} 条):")
        for w in warns[:10]:
            lines.append(f"    ! {w}")

    return {
        "style": style_key,
        "style_name": ref["name"],
        "source_kind": resolved.get("source_kind"),
        "duration": round(duration, 2),
        "edit_count": len(edits),
        "rows": rows,
        "warnings": warns,
        "summary_text": "\n".join(lines),
    }


def format_editorial_guide(
    *,
    sentence: str | None = None,
    prim: str | None = None,
    style: str | None = None,
) -> str:
    """低耗按需查询：按句子语义、原语族或节奏预设返回紧凑剪辑决策指南。"""
    sections: list[str] = []

    if style:
        presets = load_editing_presets()
        key = normalize_style_key(style)
        if key == "all":
            keys = ["xiaolin", "hetongxue", "mediastorm", "koubo_pip"]
        elif key in presets:
            keys = [key]
        else:
            raise ValueError(f"未知风格 '{style}'，可选: xiaolin, hetongxue, mediastorm, koubo_pip, all")
        sections.append("=== 剪辑节奏预设对照（节奏 ≠ 视觉主题） ===")
        for k in keys:
            p = presets[k]
            r = p["rhythm"]
            s = p["style"]
            h = p["host"]
            pip_txt = "不限" if h["pip_during_footage"] is None else f"{h['pip_during_footage']:.0%}"
            abs_txt = "不限" if h["absence_median_s"] is None else f"{h['absence_median_s']:.1f}s"
            sections.append(
                f"• [{k}] {p['name']}\n"
                f"  密度: {r['events_per_min']:.1f} 刀/分 (换镜 {r['cuts_per_min']:.1f} / 叠字图 {r['overlays_per_min']:.1f}) | "
                f"间隔中位 {r['interval_median_s']:.2f}s | 素材中位 {p['assets']['shot_median_s']:.2f}s\n"
                f"  克制: 转场 {s['transition_share']:.0%} | 低能量 {s['energy']['low']:.0%} | 高冲击 {s['impact_per_min']:.2f}/分 | "
                f"字图停留中位 {p['holds']['overlay_hold_median_s']:.1f}s\n"
                f"  主讲: 留小窗 {pip_txt} | 离开中位 {abs_txt} | "
                f"有剪辑句(全/主/陪) {p['sentences']['all_edited']:.0%}/{p['sentences']['main_edited']:.0%}/{p['sentences']['sub_edited']:.0%}"
            )

    if sentence:
        ref_file = EDITORIAL_REF_DIR / "sentence-to-koubo.md"
        queries = [q.strip().lower() for q in re.split(r"[,，、\s]+", sentence) if q.strip()]
        hits: list[str] = []
        if ref_file.is_file():
            for line in ref_file.read_text(encoding="utf-8").splitlines():
                if line.startswith("|") and not line.startswith("| :") and not line.startswith("| #"):
                    low = line.lower()
                    if any(q in low for q in queries):
                        hits.append(line)
        sections.append(f"=== 句子语义 → Auto-AiVidio 手法速查 ({sentence}) ===")
        sections.extend(hits or ["未命中对应语义，请用中文关键词如：数据,定义,列举,步骤,机制,例证,对比,转折,设问,强调,引用,时间,抖包袱,金句,章节,过程演示,陪衬"])

    if prim:
        ref_file = EDITORIAL_REF_DIR / "techniques-to-engine.md"
        queries = [q.strip().lower() for q in re.split(r"[,，、\s]+", prim) if q.strip()]
        hits = []
        if ref_file.is_file():
            for line in ref_file.read_text(encoding="utf-8").splitlines():
                if line.startswith("|") and not line.startswith("| :") and not line.startswith("| 原语"):
                    low = line.lower()
                    if any(q in low for q in queries):
                        hits.append(line)
        sections.append(f"=== 剪辑原语 → Auto-AiVidio 实现速查 ({prim}) ===")
        sections.extend(hits or ["未命中对应原语，请尝试族名或中文：CUT, TRN, CAM, LAY, TXT, GFX, 硬切, 景别, 分步, 标注, 图表"])

    if not sections:
        return format_editorial_guide(style="all")
    return "\n".join(sections)
