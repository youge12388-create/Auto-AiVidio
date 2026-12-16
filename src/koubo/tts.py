"""高拟真 AI 配音引擎（火山方舟 Doubao Seed Audio 1.5）与项目时间轴无缝重配模块。

核心能力：
1. 接入火山方舟 `POST /api/v3/contents/generations`（模型默认 `doubao-seed-audio-1-5-261128`），
   整段合成纯人声 44.1kHz 无损 WAV + 原生精准 SRT 字幕，彻底告别 `edge-tts` 逐句硬切与机器人腔；
2. 支持预置 2.0 精品音色（云舟/小天/Vivi/小何/Tim/Dacey）、声音复刻编码（`speaker://S_xxx`）
   与自定义参考音频 URL，以及自然语言口播导演提示词；
3. 支持智能裁剪过长前导空白并同步修正字幕时间戳，实现短视频“0 秒零空拍开场”；
4. 支持字符级序列对齐（`SequenceMatcher`），在给已有 `storyboard.json` 换声重配时，
   自动将所有场景、B-roll、章节、BGM 战略静音与 SFX 锚点精准映射到新声音时间轴。
"""

from __future__ import annotations

import copy
import difflib
import http.client
import json
import re
import shutil
import ssl
import subprocess
import time
import urllib.error
import urllib.request
import wave
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from .asr import import_srt_subtitles, parse_srt_text
from .config import DEFAULT_FPS, ROOT_DIR, resolve_canvas_size, resolve_ffmpeg_binaries
from .probe import probe_video
from .stock import get_secret

DEFAULT_ARK_BASE_URL = "https://ark.cn-beijing.volces.com/api/v3"
DEFAULT_ARK_AUDIO_MODEL = "doubao-seed-audio-1-5-261128"
DEFAULT_SAMPLE_RATE = 44100

ARK_PRESET_VOICES: dict[str, dict[str, str]] = {
    "yunzhou": {
        "speaker_url": "speaker://zh_male_m191_uranus_bigtts",
        "name": "云舟 2.0",
        "gender": "male",
        "language": "zh",
        "desc": "磁性沉稳男声，自然播客与知识口播首选",
    },
    "xiaotian": {
        "speaker_url": "speaker://zh_male_taocheng_uranus_bigtts",
        "name": "小天 2.0",
        "gender": "male",
        "language": "zh",
        "desc": "阳光青年男声，干练爽快、节奏轻快",
    },
    "vivi": {
        "speaker_url": "speaker://zh_female_vv_uranus_bigtts",
        "name": "Vivi 2.0",
        "gender": "female",
        "language": "zh",
        "desc": "自然流畅标准女声，真实聊天感强",
    },
    "xiaohe": {
        "speaker_url": "speaker://zh_female_xiaohe_uranus_bigtts",
        "name": "小何 2.0",
        "gender": "female",
        "language": "zh",
        "desc": "温柔知性女声，适合深度科普与叙事旁白",
    },
    "tim": {
        "speaker_url": "speaker://en_male_tim_uranus_bigtts",
        "name": "Tim 2.0",
        "gender": "male",
        "language": "en",
        "desc": "标准美式男声，适合英文/双语内容",
    },
    "dacey": {
        "speaker_url": "speaker://en_female_dacey_uranus_bigtts",
        "name": "Dacey 2.0",
        "gender": "female",
        "language": "en",
        "desc": "标准美式女声，清晰自然",
    },
}

VOICE_STYLE_PRESETS: dict[str, str] = {
    "blogger_sharp": (
        "纯人声录音棚近场干声，严格禁止任何背景音乐、环境声或音效。"
        "三十岁左右知识区头部短视频博主，面对面聊天感，语速干练略紧凑但绝不赶稿，"
        "咬字清晰自然，有真实呼吸气口、反问语气和重音强调，反差与金句处有短促有力停顿，告别播音腔与AI味"
    ),
    "podcast_calm": (
        "纯人声录音棚近场干声，严格禁止任何背景音乐、环境声或音效。"
        "成熟专业播客主理人，声音温润沉稳、松弛从容、逻辑层次分明，像跟朋友分享实战经验，自然气口连贯"
    ),
    "story_warm": (
        "纯人声录音棚近场干声，严格禁止任何背景音乐、环境声或音效。"
        "细腻真诚的故事讲述者，声线贴耳柔和、情绪起伏自然、节奏张弛有度"
    ),
    "clean_neutral": (
        "纯人声录音棚近场干声，严格禁止任何背景音乐、环境声或音效。"
        "自然流畅的中文口播讲述者，吐字清晰、节奏舒适、语调真实自然"
    ),
}

_NORM_CHAR_RE = re.compile(r"[^\u4e00-\u9fff0-9a-zA-Z]")

# 契约 X1：主时间轴绝对秒数锚点键名正则（与 schema._TIME_FIELD_HINTS 保持一致）
TIME_ANCHOR_KEY_RE = re.compile(r"^(at|t|.*_at|beats|clicks|steps|roll_start)$")
_DURATION_KEYS = {"dur", "duration", "offset_ms", "trim_start"}


def remap_time_anchors_recursive(obj: Any, map_t) -> Any:
    """按契约 X1 递归重映射任意 scene.data 或子对象中的绝对时间锚点，跳过时长键（_ms/_sec/dur/duration）。"""
    if isinstance(obj, dict):
        for k, v in list(obj.items()):
            if k.endswith(("_ms", "_sec")) or k in _DURATION_KEYS:
                continue
            if TIME_ANCHOR_KEY_RE.match(k):
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    obj[k] = map_t(float(v))
                elif isinstance(v, list):
                    remapped_list = []
                    for elem in v:
                        if isinstance(elem, (int, float)) and not isinstance(elem, bool):
                            remapped_list.append(map_t(float(elem)))
                        elif isinstance(elem, (dict, list)):
                            remapped_list.append(remap_time_anchors_recursive(elem, map_t))
                        else:
                            remapped_list.append(elem)
                    obj[k] = remapped_list
            elif isinstance(v, (dict, list)):
                remap_time_anchors_recursive(v, map_t)
    elif isinstance(obj, list):
        for elem in obj:
            if isinstance(elem, (dict, list)):
                remap_time_anchors_recursive(elem, map_t)
    return obj


def resolve_voice_reference(voice: str | None) -> tuple[str | None, str]:
    """解析音色别名或完整 URL，返回 (reference_audio_url, display_label)。"""
    raw = (voice or "yunzhou").strip()
    if not raw or raw.lower() in ("none", "prompt", "auto"):
        return None, "prompt_only"
    key = raw.lower()
    if key in ARK_PRESET_VOICES:
        meta = ARK_PRESET_VOICES[key]
        return meta["speaker_url"], f"{key} ({meta['name']})"
    if raw.startswith(("speaker://", "http://", "https://")):
        return raw, raw
    # 兼容直接传入裸 speaker id（如 zh_male_m191_uranus_bigtts 或 S_xxxx）
    if re.match(r"^[A-Za-z0-9_.\-]+$", raw):
        return f"speaker://{raw}", f"speaker://{raw}"
    raise ValueError(
        f"不支持的音色标识 '{voice}'；请使用预置别名 ({', '.join(ARK_PRESET_VOICES)}) "
        "或 speaker://... / http(s)://... 参考音频地址"
    )


_STANDALONE_NOTE_RE = re.compile(
    r"^(?:（(?P<cn>.+)）|\((?P<en>.+)\)|【(?P<bk>.+)】|\[(?P<sq>.+)\])$"
)
_LEADING_NOTE_RE = re.compile(
    r"^(?:（(?P<cn>[^）]+)）|\((?P<en>[^)]+)\)|【(?P<bk>[^】]+)】|\[(?P<sq>[^\]]+)\])\s*"
)
_INLINE_DIRECTOR_NOTE_RE = re.compile(
    r"(?:（|【|\(|\[)\s*"
    r"(?:(?:画面|动效|特效|镜头|运镜|转场|布光|空镜|实拍|B-?roll|Staging|演出布局|视觉|构图|黑话|行话)\s*[:：]|[^）)】\]]*#\d{3})"
    r"[^）)】\]]*(?:）|】|\)|\])",
    re.IGNORECASE,
)
_LEXICON_ID_RE = re.compile(r"(?:#\d{3}|F\d{2})")


def _strip_outer_brackets(text: str) -> str:
    s = text.strip()
    if len(s) >= 2 and (
        (s[0] == "（" and s[-1] == "）")
        or (s[0] == "(" and s[-1] == ")")
        or (s[0] == "【" and s[-1] == "】")
        or (s[0] == "[" and s[-1] == "]")
    ):
        return s[1:-1].strip()
    return s


def parse_director_script(lines_or_text: str | list[str]) -> dict[str, Any]:
    """解析“口播逐字稿 + 括号画面/行话注记”脚本。

    规则：
    - 独立整行被 `（...）` / `(...)` / `【...】` / `[...]` 包裹的文本，视为紧邻上一句（若在首句前则归属首句）的导演画面/行话注记；
    - 句首紧贴正文的无前缀括号（如 `（开局文字从左到右落下，说到20倍时落屏幕正中央）WorkBuddy 里…`），剥离为当前句的导演画面/行话注记；
    - 行内带明确导演前缀（如 `（画面：...）`、`（动效：...）`、`（运镜：...）`）或含 `#001` 黑话编号的括号，剥离为当前句画面注记；
    - 行内普通口播括号（如 `AI（人工智能）`）原样保留在口播中，避免误伤。
    """
    if isinstance(lines_or_text, list):
        raw_lines = [str(x).strip() for x in lines_or_text if str(x).strip()]
    else:
        raw_lines = [ln.strip() for ln in str(lines_or_text).splitlines() if ln.strip()]

    entries: list[dict[str, Any]] = []
    pending_leading_notes: list[str] = []
    has_director_notes = False

    for ln in raw_lines:
        # 跳过纯 Markdown 标题/引用/表格/分割线
        if ln.startswith(("#", ">", "|", "---", "```")):
            continue
        # 去掉列表前缀 "- " / "* "
        ln = re.sub(r"^[-*•]\s+", "", ln).strip()
        if not ln:
            continue

        # 1) 独立整行括号：导演画面/行话注记
        m_full = _STANDALONE_NOTE_RE.match(ln)
        if m_full:
            note = next(v for v in m_full.groupdict().values() if v is not None).strip()
            if note:
                has_director_notes = True
                if entries:
                    entries[-1]["visual_notes"].append(note)
                else:
                    pending_leading_notes.append(note)
            continue

        # 2) 句首紧贴正文的无前缀括号（如：（开局文字从左到右依次落下…）WorkBuddy 里最贵的模型…）
        inline_notes: list[str] = []
        working_line = ln
        while True:
            m_lead = _LEADING_NOTE_RE.match(working_line)
            if not m_lead:
                break
            lead_note = next(v for v in m_lead.groupdict().values() if v is not None).strip()
            rest = working_line[m_lead.end():].strip()
            if not rest:
                break
            if lead_note:
                has_director_notes = True
                inline_notes.append(lead_note)
            working_line = rest

        # 3) 行内显式导演前缀括号或带黑话编号的括号
        def _collect_inline(m: re.Match[str]) -> str:
            nonlocal has_director_notes
            inner = _strip_outer_brackets(m.group(0))
            if inner:
                has_director_notes = True
                inline_notes.append(inner)
            return ""

        spoken_line = _INLINE_DIRECTOR_NOTE_RE.sub(_collect_inline, working_line).strip()
        if not spoken_line:
            if inline_notes:
                if entries:
                    entries[-1]["visual_notes"].extend(inline_notes)
                else:
                    pending_leading_notes.extend(inline_notes)
            continue

        notes_here = pending_leading_notes + inline_notes
        pending_leading_notes = []
        entries.append({
            "index": len(entries) + 1,
            "spoken": spoken_line,
            "visual_notes": notes_here,
            "lexicon_ids": [],
        })

    if pending_leading_notes and entries:
        entries[-1]["visual_notes"].extend(pending_leading_notes)

    cleaned: list[str] = []
    for ent in entries:
        seen_ids: list[str] = []
        for note in ent["visual_notes"]:
            for lid in _LEXICON_ID_RE.findall(note):
                if lid not in seen_ids:
                    seen_ids.append(lid)
        ent["lexicon_ids"] = seen_ids

        s = ent["spoken"].strip()
        if not s:
            continue
        if s[-1] not in "，。！？；：,.!?;”\"'】)":
            s += "，"
        cleaned.append(s)

    joined = "".join(cleaned)
    joined = re.sub(r"[，,]{2,}", "，", joined)
    if joined.endswith(("，", ",")):
        joined = joined[:-1] + "。"

    return {
        "has_director_notes": has_director_notes,
        "spoken_text": joined,
        "entries": entries,
    }


def format_script_for_speech(lines_or_text: str | list[str]) -> str:
    """将口播逐字稿整理为自然连贯的整段台词（保留标点呼吸，自动剔除括号导演画面注记与 Markdown 标记）。"""
    parsed = parse_director_script(lines_or_text)
    spoken = parsed["spoken_text"]
    if not spoken:
        raise ValueError("口播台词为空，无法生成配音")
    return spoken


def build_clean_voice_prompt(
    spoken_text: str,
    *,
    style: str = "blogger_sharp",
    custom_prompt: str | None = None,
) -> str:
    """构造严格纯人声干声的 Seed Audio 1.5 提示词，防止全模态模型自动混入 BGM/SFX。"""
    text = format_script_for_speech(spoken_text)
    if custom_prompt and custom_prompt.strip():
        director = custom_prompt.strip()
        if "无背景音乐" not in director and "禁止任何背景音乐" not in director and "纯人声" not in director:
            director = "纯人声录音棚近场干声，严格禁止任何背景音乐与音效。" + director
    else:
        director = VOICE_STYLE_PRESETS.get(style.strip().lower(), VOICE_STYLE_PRESETS["blogger_sharp"])
    return f"{director}。请严格逐字念出以下台词，不增删不改词，不加开场白和结束语：“{text}”"


def _urlopen_with_retry(req: urllib.request.Request, *, timeout: int = 120, retries: int = 3) -> bytes:
    """对瞬时 TLS EOF / 连接重置 / 5xx 做有限次指数退避重试。"""
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code >= 500 and attempt < retries - 1:
                last_err = exc
                time.sleep(1.5 * (attempt + 1))
                continue
            raise
        except (
            urllib.error.URLError,
            ssl.SSLError,
            TimeoutError,
            ConnectionError,
            http.client.HTTPException,
            OSError,
        ) as exc:
            last_err = exc
            if attempt < retries - 1:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise
    assert last_err is not None
    raise last_err


def _download_bytes(url: str, timeout: int = 120) -> bytes:
    """支持断点续传与分块读取的健壮下载，避免 Volcengine TOS 大体积 WAV 偶发 IncompleteRead。"""
    buf = bytearray()
    total_expected: int | None = None
    last_err: Exception | None = None
    for attempt in range(6):
        headers = {"User-Agent": "KouboTTS/1.0"}
        if len(buf) > 0:
            headers["Range"] = f"bytes={len(buf)}-"
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, "status", 200)
                if len(buf) > 0 and status == 200:
                    # 远端不支持 Range，重头接收
                    buf.clear()
                cl = resp.headers.get("Content-Length")
                if cl and cl.isdigit():
                    expected_here = int(cl)
                    total_expected = (len(buf) + expected_here) if status == 206 else expected_here
                while True:
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    buf.extend(chunk)
            if total_expected is None or len(buf) >= total_expected:
                return bytes(buf)
            last_err = http.client.IncompleteRead(bytes(buf[:64]), total_expected - len(buf))
        except (
            urllib.error.URLError,
            ssl.SSLError,
            TimeoutError,
            ConnectionError,
            http.client.HTTPException,
            OSError,
        ) as exc:
            last_err = exc
        time.sleep(min(4.0, 1.0 + attempt * 0.8))
    if last_err is not None:
        raise last_err
    return bytes(buf)


def _trim_leading_silence_wav(
    wav_path: Path,
    *,
    threshold_db: float = -42.0,
    keep_lead_sec: float = 0.04,
    min_trim_sec: float = 0.12,
) -> float:
    """若开头存在超过 min_trim_sec 的静默空白，平滑裁掉并保留 keep_lead_sec 气口，返回裁剪秒数。"""
    with wave.open(str(wav_path), "rb") as wf:
        n_ch = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sr = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    if sampwidth != 2 or n_frames < int(sr * 0.2):
        return 0.0

    pcm = np.frombuffer(raw, dtype=np.int16).reshape(-1, n_ch)
    mono = np.mean(pcm.astype(np.float32), axis=1) / 32768.0
    win = max(64, int(0.01 * sr))
    n_blk = len(mono) // win
    if n_blk < 4:
        return 0.0

    blks = mono[: n_blk * win].reshape(n_blk, win)
    rms = np.sqrt(np.mean(blks * blks, axis=1)) + 1e-12
    db = 20.0 * np.log10(rms)
    active = np.where(db > threshold_db)[0]
    if len(active) == 0:
        return 0.0

    first_active_sec = (int(active[0]) * win) / sr
    trim_sec = max(0.0, first_active_sec - keep_lead_sec)
    if trim_sec < min_trim_sec:
        return 0.0

    start_frame = int(round(trim_sec * sr))
    if start_frame <= 0 or start_frame >= n_frames - int(sr * 0.2):
        return 0.0

    trimmed = pcm[start_frame:].copy()
    # 8ms 微淡入避免裁切点爆音
    fade_n = min(int(0.008 * sr), len(trimmed))
    if fade_n > 1:
        ramp = np.linspace(0.0, 1.0, fade_n, dtype=np.float32)[:, None]
        trimmed[:fade_n] = np.clip(trimmed[:fade_n].astype(np.float32) * ramp, -32768, 32767).astype(np.int16)

    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(n_ch)
        wf.setsampwidth(sampwidth)
        wf.setframerate(sr)
        wf.writeframes(trimmed.tobytes())

    return round(start_frame / sr, 4)


def _format_srt_ts(sec: float) -> str:
    ms_total = max(0, int(round(sec * 1000.0)))
    h, rem = divmod(ms_total, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def shift_srt_text(srt_text: str, offset_sec: float) -> str:
    """将标准 SRT 文本的所有时间戳平移 offset_sec（通常为负值以配合前导静音裁剪）。"""
    if abs(offset_sec) < 1e-4:
        return srt_text
    entries = parse_srt_text(srt_text, strip_trailing_punct=False, max_chars=0)
    if not entries:
        return srt_text
    blocks: list[str] = []
    for idx, item in enumerate(entries, start=1):
        st = max(0.0, float(item["start"]) + offset_sec)
        ed = max(st + 0.08, float(item["end"]) + offset_sec)
        blocks.append(f"{idx}\n{_format_srt_ts(st)} --> {_format_srt_ts(ed)}\n{item['text']}")
    return "\n\n".join(blocks) + "\n"


def get_wav_duration(wav_path: Path) -> float:
    """读取 WAV 文件精确时长（秒）。"""
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        n = wf.getnframes()
        return round(n / float(sr), 4) if sr > 0 else 0.0


_ARK_FALLBACK_HTTP_CODES = {401, 402, 403, 429}


def _resolve_ark_api_keys() -> list[str]:
    """按优先级收集火山方舟 API Key：ARK_API_KEY -> ARK_API_KEYS -> secrets/ark_api_keys.txt。"""
    candidates: list[str] = []
    for env_name in ("ARK_API_KEY", "ARK_API_KEYS"):
        raw = get_secret(env_name)
        if raw:
            for part in re.split(r"[\s,;]+", raw):
                tok = part.strip().strip('"').strip("'")
                if tok:
                    candidates.append(tok)

    secrets_file = ROOT_DIR / "secrets" / "ark_api_keys.txt"
    if secrets_file.exists():
        for raw_line in secrets_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            tok = line.strip('"').strip("'")
            if tok:
                candidates.append(tok)

    seen: set[str] = set()
    ordered: list[str] = []
    for key in candidates:
        if key not in seen:
            seen.add(key)
            ordered.append(key)
    return ordered


def synthesize_ark_seed_audio(
    spoken_text: str,
    out_wav_path: str | Path,
    *,
    out_srt_path: str | Path | None = None,
    voice: str = "yunzhou",
    style: str = "blogger_sharp",
    custom_prompt: str | None = None,
    speech_rate: int = 0,
    loudness_rate: int = 0,
    pitch_rate: int = 0,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    include_subtitles: bool = True,
    trim_lead_silence: bool = True,
    timeout: int = 300,
) -> dict[str, Any]:
    """调用火山方舟 Doubao Seed Audio 1.5 生成整段纯人声 WAV（可选原生 SRT），支持多 Key 额度耗尽自动切换。"""
    api_keys = _resolve_ark_api_keys()
    if not api_keys:
        raise RuntimeError(
            "未检测到 ARK_API_KEY；请在环境变量、项目根目录 .env 或 secrets/ark_api_keys.txt 中配置后重试。"
        )
    base_url = (get_secret("ARK_BASE_URL") or DEFAULT_ARK_BASE_URL).rstrip("/")
    model = get_secret("ARK_AUDIO_MODEL") or DEFAULT_ARK_AUDIO_MODEL

    ref_url, voice_label = resolve_voice_reference(voice)
    prompt_text = build_clean_voice_prompt(spoken_text, style=style, custom_prompt=custom_prompt)

    content: list[dict[str, Any]] = [{"type": "text", "text": prompt_text}]
    if ref_url:
        content.append(
            {
                "type": "audio_url",
                "audio_url": {"url": ref_url},
                "role": "reference_audio",
            }
        )

    payload: dict[str, Any] = {
        "model": model,
        "content": content,
        "output_format": "wav",
        "audio_config": {
            "sample_rate": int(sample_rate),
            "speech_rate": int(max(-50, min(100, speech_rate))),
            "loudness_rate": int(max(-50, min(100, loudness_rate))),
            "pitch_rate": int(max(-12, min(12, pitch_rate))),
        },
        "watermark": False,
    }
    if include_subtitles:
        payload["include"] = ["subtitles.srt"]

    endpoint = f"{base_url}/contents/generations"
    payload_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    resp_obj: dict[str, Any] | None = None
    for idx, api_key in enumerate(api_keys):
        req = urllib.request.Request(
            endpoint,
            data=payload_bytes,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        try:
            raw_body = _urlopen_with_retry(req, timeout=timeout, retries=3)
            resp_obj = json.loads(raw_body.decode("utf-8"))
            break
        except urllib.error.HTTPError as exc:
            err_msg = exc.read().decode("utf-8", errors="replace")[:600]
            if exc.code in _ARK_FALLBACK_HTTP_CODES and idx + 1 < len(api_keys):
                masked = f"...{api_key[-5:]}" if len(api_key) > 5 else "***"
                print(f"[tts] 密钥 {masked} 返回 HTTP {exc.code}，自动切换备用密钥 ({idx + 2}/{len(api_keys)})")
                continue
            raise RuntimeError(f"火山方舟 Seed Audio 请求失败 (HTTP {exc.code}): {err_msg}") from exc
    assert resp_obj is not None

    content_out = resp_obj.get("content") or {}
    audios = content_out.get("audios") or []
    if not audios or not audios[0].get("url"):
        raise RuntimeError(f"火山方舟未返回音频下载地址: {json.dumps(resp_obj, ensure_ascii=False)[:500]}")

    out_wav = Path(out_wav_path)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    wav_bytes = _download_bytes(str(audios[0]["url"]), timeout=timeout)
    out_wav.write_bytes(wav_bytes)

    lead_trim_sec = _trim_leading_silence_wav(out_wav) if trim_lead_silence else 0.0
    actual_dur = get_wav_duration(out_wav)

    srt_saved: Path | None = None
    srt_text: str = ""
    subtitles_out = content_out.get("subtitles") or []
    if subtitles_out and subtitles_out[0].get("url"):
        srt_raw = _download_bytes(str(subtitles_out[0]["url"]), timeout=60).decode("utf-8", errors="replace")
        srt_text = shift_srt_text(srt_raw, -lead_trim_sec) if lead_trim_sec > 0 else srt_raw
        if out_srt_path is not None:
            srt_saved = Path(out_srt_path)
            srt_saved.parent.mkdir(parents=True, exist_ok=True)
            srt_saved.write_text(srt_text, encoding="utf-8")

    return {
        "provider": "volcengine_ark",
        "model": str(resp_obj.get("model") or model),
        "request_id": str(resp_obj.get("id") or ""),
        "voice": voice_label,
        "voice_ref": ref_url or "",
        "style": style,
        "speech_rate": payload["audio_config"]["speech_rate"],
        "sample_rate": int(sample_rate),
        "wav_path": str(out_wav),
        "srt_path": str(srt_saved) if srt_saved else "",
        "has_srt": bool(srt_text.strip()),
        "lead_trim_sec": lead_trim_sec,
        "duration_sec": actual_dur,
        "usage": resp_obj.get("usage") or {},
    }


def _chars_with_times(subs: list[dict[str, Any]]) -> tuple[str, list[float]]:
    """将字幕列表展平为归一化字符序列与逐字近似时间戳，用于鲁棒对齐。"""
    chars: list[str] = []
    times: list[float] = []
    for item in subs:
        st = float(item.get("start", 0.0))
        ed = max(st + 0.04, float(item.get("end", st + 0.04)))
        norm = _NORM_CHAR_RE.sub("", str(item.get("text", "")).lower())
        if not norm:
            continue
        n = len(norm)
        for i, ch in enumerate(norm):
            frac = (i + 0.5) / n
            chars.append(ch)
            times.append(st + (ed - st) * frac)
    return "".join(chars), times


def build_time_mapper(
    old_subs: list[dict[str, Any]],
    new_subs: list[dict[str, Any]],
    old_duration: float,
    new_duration: float,
):
    """基于字符序列对齐构建单调分段线性时间映射函数 old_t -> new_t。"""
    old_dur = max(0.1, float(old_duration))
    new_dur = max(0.1, float(new_duration))

    old_str, old_times = _chars_with_times(old_subs)
    new_str, new_times = _chars_with_times(new_subs)

    anchors: list[tuple[float, float]] = [(0.0, 0.0)]
    if old_str and new_str:
        matcher = difflib.SequenceMatcher(None, old_str, new_str, autojunk=False)
        for block in matcher.get_matching_blocks():
            if block.size <= 0:
                continue
            # 取每个匹配块的首尾字符作为锚点，保证句子起止边界高度贴合
            sample_offsets = [0]
            if block.size >= 4:
                sample_offsets.append(block.size // 2)
            if block.size >= 2:
                sample_offsets.append(block.size - 1)
            for off in sample_offsets:
                ot = old_times[block.a + off]
                nt = new_times[block.b + off]
                if ot > anchors[-1][0] + 0.02 and nt >= anchors[-1][1]:
                    anchors.append((ot, nt))

    # 尾端点对齐总时长
    if old_dur > anchors[-1][0] + 0.01:
        anchors.append((old_dur, max(anchors[-1][1], new_dur)))
    else:
        anchors[-1] = (old_dur, new_dur)

    xs = [p[0] for p in anchors]
    ys = [p[1] for p in anchors]

    def map_t(t: float) -> float:
        val = float(t)
        if val <= 0.0:
            return 0.0
        if val >= old_dur:
            return round(new_dur, 3)
        mapped = float(np.interp(val, xs, ys))
        return round(max(0.0, min(new_dur, mapped)), 3)

    return map_t


def remap_storyboard_timings(
    storyboard: dict[str, Any],
    old_subs: list[dict[str, Any]],
    new_subs: list[dict[str, Any]],
    old_duration: float,
    new_duration: float,
) -> dict[str, Any]:
    """按新旧字幕对齐曲线重映射 storyboard.json 中的全部时间节点，保持分镜与音效精准卡点。"""
    sb = copy.deepcopy(storyboard)
    map_t = build_time_mapper(old_subs, new_subs, old_duration, new_duration)
    new_dur = round(float(new_duration), 3)

    def _remap_span(item: dict[str, Any]) -> None:
        if "start" in item:
            item["start"] = map_t(float(item["start"]))
        if "end" in item:
            item["end"] = map_t(float(item["end"]))
        if "start" in item and "end" in item and item["end"] <= item["start"]:
            item["end"] = round(min(new_dur, item["start"] + 0.15), 3)

    for ch in sb.get("chapters") or []:
        if "start" in ch:
            ch["start"] = map_t(float(ch["start"]))

    for p in sb.get("person") or []:
        if "t" in p:
            p["t"] = map_t(float(p["t"]))

    for sw in sb.get("theme_switches") or []:
        if isinstance(sw, dict) and isinstance(sw.get("t"), (int, float)) and not isinstance(sw.get("t"), bool):
            sw["t"] = map_t(float(sw["t"]))

    meta = sb.get("meta")
    if isinstance(meta, dict) and isinstance(meta.get("polarity_plan"), list):
        for seg in meta["polarity_plan"]:
            if isinstance(seg, dict):
                _remap_span(seg)

    clips = sb.get("media_clips") or []
    for clip in clips:
        _remap_span(clip)
        bkeys = clip.get("box_keys")
        if isinstance(bkeys, list):
            for bk in bkeys:
                if isinstance(bk, dict) and isinstance(bk.get("t"), (int, float)) and not isinstance(bk.get("t"), bool):
                    bk["t"] = map_t(float(bk["t"]))
    # 若首段原来从 0 开始，保持 0.0；末段原本到片尾则对齐 new_dur
    if clips:
        if float((storyboard.get("media_clips") or [{}])[0].get("start", 1.0)) <= 0.05:
            clips[0]["start"] = 0.0

    scenes = sb.get("scenes") or []
    orig_scenes = storyboard.get("scenes") or []
    for idx, sc in enumerate(scenes):
        orig_sc = orig_scenes[idx] if idx < len(orig_scenes) and isinstance(orig_scenes[idx], dict) else {}
        old_sc_start = float(orig_sc.get("start", sc.get("start", 0.0)))
        _remap_span(sc)
        new_sc_start = float(sc.get("start", 0.0))
        for cue in sc.get("speech_cues") or []:
            if not isinstance(cue, dict):
                continue
            if cue.get("t") is not None:
                try:
                    new_t = map_t(float(cue["t"]))
                    cue["t"] = new_t
                    cue["local_t"] = round(new_t - new_sc_start, 3)
                except (TypeError, ValueError):
                    pass
            elif cue.get("local_t") is not None:
                try:
                    new_t = map_t(old_sc_start + float(cue["local_t"]))
                    cue["t"] = new_t
                    cue["local_t"] = round(new_t - new_sc_start, 3)
                except (TypeError, ValueError):
                    pass
        data = sc.get("data")
        if isinstance(data, dict):
            # 契约 X1：递归重映射全部主轴时间锚点（含嵌套 tokens[].at / nodes[].at / keys[].t 等）
            remap_time_anchors_recursive(data, map_t)
        fzs = sc.get("focus_zooms")
        if isinstance(fzs, list):
            for fz in fzs:
                if isinstance(fz, dict):
                    _remap_span(fz)
                    remap_time_anchors_recursive(fz, map_t)
                    if isinstance(fz.get("cut_at"), (int, float)) and not isinstance(fz.get("cut_at"), bool):
                        fz["cut_at"] = map_t(float(fz["cut_at"]))
        lovs = sc.get("lottie_overlays")
        if isinstance(lovs, list):
            for lov in lovs:
                if isinstance(lov, dict):
                    _remap_span(lov)
        # 末场原本贴片尾时自动贴齐新片尾
        if idx == len(scenes) - 1 and idx < len(orig_scenes):
            if float(orig_scenes[idx].get("end", 0.0)) >= float(old_duration) - 0.15:
                sc["end"] = new_dur
    if scenes and orig_scenes and float(orig_scenes[0].get("start", 1.0)) <= 0.05:
        scenes[0]["start"] = 0.0

    for ct_owner in (sb, sb.get("meta") if isinstance(sb.get("meta"), dict) else None):
        if isinstance(ct_owner, dict) and isinstance(ct_owner.get("camera_track"), list):
            for cue in ct_owner["camera_track"]:
                if isinstance(cue, dict):
                    _remap_span(cue)
                    remap_time_anchors_recursive(cue, map_t)
                    if isinstance(cue.get("cut_at"), (int, float)) and not isinstance(cue.get("cut_at"), bool):
                        cue["cut_at"] = map_t(float(cue["cut_at"]))

    aud = sb.get("audio")
    if isinstance(aud, dict):
        orig_segs = (storyboard.get("audio") or {}).get("bgm_segments") or []
        segs = aud.get("bgm_segments") or []
        for idx, seg in enumerate(segs):
            _remap_span(seg)
            if idx == 0 and idx < len(orig_segs) and float(orig_segs[idx].get("start", 1.0)) <= 0.05:
                seg["start"] = 0.0
            if idx == len(segs) - 1 and idx < len(orig_segs) and float(orig_segs[idx].get("end", 0.0)) >= float(old_duration) - 0.15:
                seg["end"] = new_dur
        for cue in aud.get("sfx_cues") or []:
            if not isinstance(cue, dict):
                continue
            if isinstance(cue.get("t"), (int, float)) and not isinstance(cue.get("t"), bool):
                cue["t"] = map_t(float(cue["t"]))
            # sfx_cues[].steps 是绝对秒数数组，需重映射；layers[] 内是相对 offset_ms，不重映射
            if isinstance(cue.get("steps"), list):
                cue["steps"] = [
                    map_t(float(st_v)) if (isinstance(st_v, (int, float)) and not isinstance(st_v, bool)) else st_v
                    for st_v in cue["steps"]
                ]
        # 新生成的高保真干声默认走干净通透路径
        if aud.get("voice_denoise", "auto") == "auto":
            aud["voice_denoise"] = "auto"

    return sb


def remap_visual_script_timings(
    script_data: dict[str, Any],
    old_subs: list[dict[str, Any]],
    new_subs: list[dict[str, Any]],
    old_duration: float,
    new_duration: float,
) -> dict[str, Any]:
    """按同一字符时间曲线重映射 visual_script.json 中每幕起止与 speech_cues 锚点。"""
    vs = copy.deepcopy(script_data)
    map_t = build_time_mapper(old_subs, new_subs, old_duration, new_duration)
    new_dur = round(float(new_duration), 3)
    orig_shots = list(script_data.get("shots") or [])
    shots = list(vs.get("shots") or [])
    for idx, sh in enumerate(shots):
        if not isinstance(sh, dict):
            continue
        orig_sh = orig_shots[idx] if idx < len(orig_shots) and isinstance(orig_shots[idx], dict) else {}
        old_start = float(orig_sh.get("start", sh.get("start", 0.0)))
        old_end = float(orig_sh.get("end", sh.get("end", old_start)))
        new_start = map_t(old_start)
        new_end = map_t(old_end)
        if idx == len(shots) - 1 and old_end >= float(old_duration) - 0.15:
            new_end = new_dur
        if new_end <= new_start:
            new_end = round(min(new_dur, new_start + 0.15), 3)
        sh["start"] = round(new_start, 3)
        sh["end"] = round(new_end, 3)
        for cue in sh.get("speech_cues") or []:
            if not isinstance(cue, dict):
                continue
            if cue.get("t") is not None:
                try:
                    new_t = map_t(float(cue["t"]))
                    cue["t"] = new_t
                    cue["local_t"] = round(new_t - float(sh["start"]), 3)
                except (TypeError, ValueError):
                    pass
            elif cue.get("local_t") is not None:
                try:
                    new_t = map_t(old_start + float(cue["local_t"]))
                    cue["t"] = new_t
                    cue["local_t"] = round(new_t - float(sh["start"]), 3)
                except (TypeError, ValueError):
                    pass
    if isinstance(vs.get("meta"), dict):
        vs["meta"]["duration"] = new_dur
    return vs


def _mux_voice_to_blank_video(
    wav_path: Path,
    out_mp4: Path,
    *,
    width: int = 1920,
    height: int = 1080,
    fps: int = DEFAULT_FPS,
) -> None:
    """为纯配音无出镜项目生成暗色画布 + 高码率 AAC 256k 音轨的基准 MP4。"""
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    dur = get_wav_duration(wav_path)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_bin,
        "-y",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"color=c=#0B0E17:s={width}x{height}:r={fps}:d={dur:.4f}",
        "-i",
        str(wav_path),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "256k",
        "-ar",
        str(DEFAULT_SAMPLE_RATE),
        "-ac",
        "2",
        "-shortest",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)


def _replace_video_audio_track(src_mp4: Path, wav_path: Path, out_mp4: Path) -> None:
    """保留原有视频画面，仅替换音轨为新生成的高码率配音。"""
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    tmp_out = out_mp4.with_suffix(".tmp.mp4")
    cmd = [
        ffmpeg_bin,
        "-y",
        "-v",
        "error",
        "-i",
        str(src_mp4),
        "-i",
        str(wav_path),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "256k",
        "-ar",
        str(DEFAULT_SAMPLE_RATE),
        "-ac",
        "2",
        "-shortest",
        str(tmp_out),
    ]
    subprocess.run(cmd, check=True)
    shutil.move(str(tmp_out), str(out_mp4))


def _load_project_script_text(project_dir: Path, script_path: str | Path | None = None, text: str | None = None) -> str:
    """按优先级提取口播逐字稿：显式 text > 显式脚本文件 > tts_timing.json > subtitles.json。"""
    if text and text.strip():
        return text.strip()
    if script_path:
        p = Path(script_path).resolve()
        if not p.is_file():
            raise FileNotFoundError(f"找不到脚本文本文件: {p}")
        return p.read_text(encoding="utf-8")

    timing_file = project_dir / "tts_timing.json"
    if timing_file.is_file():
        try:
            data = json.loads(timing_file.read_text(encoding="utf-8"))
            subs = data.get("subtitles") or []
            lines = [str(s.get("text", "")).strip() for s in subs if str(s.get("text", "")).strip()]
            if lines:
                return "\n".join(lines)
        except Exception:
            pass

    subs_file = project_dir / "subtitles.json"
    if subs_file.is_file():
        subs = json.loads(subs_file.read_text(encoding="utf-8"))
        lines = [str(s.get("text", "")).strip() for s in subs if str(s.get("text", "")).strip()]
        if lines:
            return "\n".join(lines)

    raise FileNotFoundError(
        f"未提供 --text / --script，且项目目录 {project_dir} 下缺少 tts_timing.json 或 subtitles.json"
    )


def generate_project_voiceover(
    project_dir: str | Path,
    *,
    text: str | None = None,
    script_path: str | Path | None = None,
    voice: str = "yunzhou",
    style: str = "blogger_sharp",
    custom_prompt: str | None = None,
    speech_rate: int = 0,
    loudness_rate: int = 0,
    pitch_rate: int = 0,
    max_sub_chars: int = 16,
    aspect: str | None = None,
    no_presenter: bool | None = None,
    create_blank_video: bool = True,
    sync_storyboard: bool = True,
    backup_existing: bool = True,
) -> dict[str, Any]:
    """为项目生成豆包 Seed Audio 1.5 纯人声干声，并自动更新项目基准音视频、字幕与分镜时间轴。"""
    proj = Path(project_dir).resolve()
    proj.mkdir(parents=True, exist_ok=True)

    # 读取旧状态（用于备份与分镜时间轴对齐）
    sb_path = proj / "storyboard.json"
    old_sb: dict[str, Any] | None = None
    if sb_path.is_file():
        old_sb = json.loads(sb_path.read_text(encoding="utf-8"))

    old_subs_path = proj / "subtitles.json"
    old_subs: list[dict[str, Any]] = (
        json.loads(old_subs_path.read_text(encoding="utf-8")) if old_subs_path.is_file() else []
    )
    old_probe_path = proj / "probe.json"
    old_duration = 0.0
    if old_probe_path.is_file():
        old_duration = float(json.loads(old_probe_path.read_text(encoding="utf-8")).get("duration", 0.0))
    elif old_subs:
        old_duration = float(old_subs[-1].get("end", 0.0))

    spoken_raw = _load_project_script_text(proj, script_path=script_path, text=text)

    # 先写入临时文件，确认远端合成成功后再备份旧文件并原子替换，避免失败留脏状态
    tmp_wav = proj / ".voice_master.new.wav"
    tmp_srt = proj / ".input.new.srt"
    try:
        synth_res = synthesize_ark_seed_audio(
            spoken_raw,
            tmp_wav,
            out_srt_path=tmp_srt,
            voice=voice,
            style=style,
            custom_prompt=custom_prompt,
            speech_rate=speech_rate,
            loudness_rate=loudness_rate,
            pitch_rate=pitch_rate,
            include_subtitles=True,
            trim_lead_silence=True,
        )
    except Exception:
        for p in (tmp_wav, tmp_srt):
            if p.exists():
                p.unlink()
        raise

    # 合成成功后，安全备份旧配音与分镜，方便用户随时 A/B 试听对比或回滚
    backup_dir: Path | None = None
    if backup_existing and ((proj / "voice_master.wav").is_file() or (proj / "output" / "final.mp4").is_file()):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_dir = proj / "backups" / f"before_tts_{stamp}"
        backup_dir.mkdir(parents=True, exist_ok=True)
        for rel in (
            "voice_master.wav",
            "input.srt",
            "subtitles.json",
            "tts_timing.json",
            "storyboard.json",
            "output/final.mp4",
            "output/stems/voice.wav",
        ):
            src = proj / rel
            if src.is_file():
                dst = backup_dir / Path(rel).name
                if dst.exists():
                    dst = backup_dir / rel.replace("/", "_")
                shutil.copy2(src, dst)

    voice_wav = proj / "voice_master.wav"
    input_srt = proj / "input.srt"
    shutil.move(str(tmp_wav), str(voice_wav))
    synth_res["wav_path"] = str(voice_wav)
    if tmp_srt.is_file():
        shutil.move(str(tmp_srt), str(input_srt))
        synth_res["srt_path"] = str(input_srt)

    new_duration = float(synth_res["duration_sec"])

    # 判断画布尺寸与是否为纯配音无出镜项目
    meta = dict((old_sb or {}).get("meta") or {})
    if aspect:
        meta["aspect"] = aspect
    width, height, _ = resolve_canvas_size(meta)
    is_no_presenter = bool(meta.get("no_presenter", False)) if no_presenter is None else bool(no_presenter)

    input_mp4 = proj / "input.mp4"
    cut_mp4 = proj / "cut.mp4"
    if is_no_presenter and not create_blank_video:
        info = {
            "width": int(width),
            "height": int(height),
            "fps": float(DEFAULT_FPS),
            "duration": round(float(new_duration), 4),
            "has_video": False,
            "audio_only": True,
        }
    elif is_no_presenter or not input_mp4.is_file():
        _mux_voice_to_blank_video(voice_wav, input_mp4, width=width, height=height, fps=DEFAULT_FPS)
        shutil.copy2(input_mp4, cut_mp4)
        info = probe_video(input_mp4)
    else:
        _replace_video_audio_track(input_mp4, voice_wav, input_mp4)
        shutil.copy2(input_mp4, cut_mp4)
        info = probe_video(input_mp4)
    if is_no_presenter:
        info["no_presenter"] = True

    # 刷新 probe.json & cut_report.json
    (proj / "probe.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    cut_rep = {
        "skipped": True,
        "original_duration": round(float(info["duration"]), 4),
        "cut_duration": round(float(info["duration"]), 4),
        "silences": [],
        "keep_intervals": [[0.0, round(float(info["duration"]), 4)]],
    }
    (proj / "cut_report.json").write_text(json.dumps(cut_rep, ensure_ascii=False, indent=2), encoding="utf-8")

    # 导入原生 SRT 为标准 subtitles.json / transcript.json / transcript.txt
    if not input_srt.is_file():
        raise RuntimeError("Seed Audio 未返回字幕 SRT 文件，无法自动构建字幕时间轴")
    asr_res = import_srt_subtitles(
        input_srt,
        proj,
        duration=float(info["duration"]),
        max_chars=max(0, int(max_sub_chars)),
    )
    new_subs = json.loads((proj / "subtitles.json").read_text(encoding="utf-8"))

    # 写入脱敏的 tts_timing.json（不含任何密钥）
    timing_payload = {
        "provider": synth_res["provider"],
        "model": synth_res["model"],
        "voice": synth_res["voice"],
        "voice_ref": synth_res["voice_ref"],
        "style": synth_res["style"],
        "speech_rate": synth_res["speech_rate"],
        "sample_rate": synth_res["sample_rate"],
        "lead_trim_sec": synth_res["lead_trim_sec"],
        "total_duration_sec": round(float(info["duration"]), 3),
        "line_count": len(new_subs),
        "subtitles": [
            {
                "index": idx,
                "start": float(s["start"]),
                "end": float(s["end"]),
                "dur": round(max(0.01, float(s["end"]) - float(s["start"])), 3),
                "text": str(s["text"]),
            }
            for idx, s in enumerate(new_subs, start=1)
        ],
    }
    if is_no_presenter:
        timing_payload["no_presenter"] = True
    (proj / "tts_timing.json").write_text(
        json.dumps(timing_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 若项目已有 storyboard.json，自动把全部镜头、BGM 静音和 SFX 时间轴精准映射到新声音
    storyboard_remapped = False
    visual_script_remapped = False
    if sync_storyboard and old_sb is not None and old_subs and old_duration > 0.1:
        remapped_sb = remap_storyboard_timings(
            old_sb,
            old_subs,
            new_subs,
            old_duration=old_duration,
            new_duration=float(info["duration"]),
        )
        sb_path.write_text(json.dumps(remapped_sb, ensure_ascii=False, indent=2), encoding="utf-8")
        storyboard_remapped = True
        for vs_name in ("visual_script.json", "visual_script.resolved.json"):
            vs_path = proj / vs_name
            if not vs_path.is_file():
                continue
            try:
                vs_data = json.loads(vs_path.read_text(encoding="utf-8"))
                if isinstance(vs_data, dict) and isinstance(vs_data.get("shots"), list):
                    remapped_vs = remap_visual_script_timings(
                        vs_data,
                        old_subs,
                        new_subs,
                        old_duration=old_duration,
                        new_duration=float(info["duration"]),
                    )
                    vs_path.write_text(json.dumps(remapped_vs, ensure_ascii=False, indent=2), encoding="utf-8")
                    if vs_name == "visual_script.json":
                        visual_script_remapped = True
            except Exception:
                pass

    return {
        **synth_res,
        "project": str(proj),
        "video_duration_sec": round(float(info["duration"]), 3),
        "subtitles_count": int(asr_res["subtitles_count"]),
        "storyboard_remapped": storyboard_remapped,
        "visual_script_remapped": visual_script_remapped,
        "backup_dir": str(backup_dir) if backup_dir else "",
    }
