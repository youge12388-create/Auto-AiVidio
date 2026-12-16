"""多源动效音效智能检索、口碑筛选、声学包络质检与一键标准化安装模块。

融合 `vibe-motion/sound`（浙大猫学长）Sound Skill 核心机制与 `Auto-AiVidio` 本地 Foley 体系：
1. 可配置多源检索优先级（默认：kenney -> freesound -> mixkit -> pixabay，见 assets/audio/sfx_sources.json）；
2. Freesound 免 Key 并发多页抓取 + 按下载量重排 + 下载量/评分人数/上传者设备描述/许可证多维质评（同时兼容 FREESOUND_API_KEY）；
3. Mixkit 免 Key 免费商用动效直链检索；Kenney 随仓 23 类 CC0 实录毫秒检索；Pixabay 恪守反爬边界仅索引本地投放池；
4. FFmpeg + NumPy 声学质检（首尾静音、瞬态起音、峰值时刻、尾音长度、RMS/峰值、12 格 ASCII 能量包络条），让 AI Agent 无需耳朵也能精准判断贴合度；
5. 6 路并发下载（针对 Freesound 单连接 ~80 KB/s 限速）、去静音 48kHz 标准化转码、自动登记版权署名清单（sfx_credits.json / sfx_manifest.json）。
"""

from __future__ import annotations

import html
import json
import math
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from .config import (
    ASSETS_AUDIO_CUSTOM_DIR,
    ASSETS_AUDIO_PIXABAY_DIR,
    ASSETS_AUDIO_SFX_CONFIG_PATH,
    ROOT_DIR,
    resolve_ffmpeg_binaries,
)

SAMPLE_RATE = 48000
_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AutoAiVidio-SoundSkill/1.0"}
_AUDIO_EXTS = {".wav", ".mp3", ".ogg", ".flac", ".m4a"}

_CACHE_DIR = Path.home() / ".cache" / "koubo-sfx"
_INDEX_PATH = _CACHE_DIR / "index.json"
_LEGACY_VIBE_INDEX_PATH = Path.home() / ".cache" / "sfx-sources" / "index.json"

FS_LICENSE_FILTERS: dict[str, str | None] = {
    "cc0": '"Creative Commons 0"',
    "by": '("Attribution" OR "Creative Commons 0")',
    "any": None,
}
FS_LICENSE_SHORT: dict[str, str] = {
    "Creative Commons 0": "CC0",
    "Attribution": "BY",
    "Attribution NonCommercial": "BY-NC",
    "Attribution-NonCommercial": "BY-NC",
    "Sampling+": "Sampling+",
}
FS_SORT_PARAMS: dict[str, str] = {
    "downloads": "Downloads (most first)",
    "rating": "Rating (highest first)",
    "relevance": "Automatic by relevance",
    "short": "Duration (shortest first)",
}

_SPARK_CHARS = "▁▂▃▄▅▆▇█"


def _load_env_secret(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if val:
        return val
    env_file = ROOT_DIR / ".env"
    if env_file.is_file():
        for raw in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == name:
                return v.strip().strip('"').strip("'")
    return ""


def load_sfx_source_config(config_path: Path = ASSETS_AUDIO_SFX_CONFIG_PATH) -> dict[str, Any]:
    """加载 assets/audio/sfx_sources.json 搜索优先级与选材配置。"""
    default_cfg: dict[str, Any] = {
        "version": 1,
        "search_priority": ["kenney", "freesound", "mixkit", "pixabay"],
        "external_search_priority": ["freesound", "mixkit", "pixabay"],
        "default_license": "by",
        "commercial_safe_licenses": ["CC0", "BY", "Mixkit Free", "Pixabay Content License"],
        "reject_licenses_in_commercial": ["BY-NC", "BY-NC-SA", "BY-NC-ND", "Sampling+"],
        "download_parallelism": 6,
        "normalize_defaults": {
            "sample_rate": SAMPLE_RATE,
            "channels": 2,
            "trim_silence": True,
            "silence_threshold_db": -48.0,
            "target_rms": 0.17,
            "max_peak": 0.68,
        },
        "selection_heuristics": {
            "lofi_description_flags": [
                "built-in mic",
                "builtin mic",
                "phone mic",
                "iphone mic",
                "laptop mic",
                "made with my mouth",
                "with my mouth",
                "my mouth",
                "vocal imitation",
                "mouth sound",
            ],
            "pro_recorder_signals": [
                "zoom h",
                "zoom f",
                "sound devices",
                "tascam",
                "sennheiser",
                "rode ",
                "neumann",
                "shure",
                "contact mic",
                "foley",
                "field recording",
                "studio",
            ],
        },
        "providers": {},
        "slot_queries": {},
    }
    if config_path.is_file():
        try:
            loaded = json.loads(config_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                merged = {**default_cfg, **loaded}
                return merged
        except Exception:
            pass
    return default_cfg


def resolve_source_priority(
    sources: list[str] | str | None = None,
    *,
    external_only: bool = False,
    config: dict[str, Any] | None = None,
) -> list[str]:
    """解析最终生效的音效库检索优先级顺序（CLI 参数 > 环境变量 KOUBO_SFX_SOURCES > sfx_sources.json）。"""
    cfg = config or load_sfx_source_config()
    valid = {"kenney", "freesound", "mixkit", "pixabay"}
    raw_list: list[str] = []
    if isinstance(sources, str) and sources.strip():
        raw_list = [s.strip().lower() for s in sources.split(",") if s.strip()]
    elif isinstance(sources, list) and sources:
        raw_list = [str(s).strip().lower() for s in sources if str(s).strip()]
    else:
        env_val = os.environ.get("KOUBO_SFX_SOURCES", "").strip()
        if env_val:
            raw_list = [s.strip().lower() for s in env_val.split(",") if s.strip()]
        else:
            key = "external_search_priority" if external_only else "search_priority"
            raw_list = [str(s).strip().lower() for s in (cfg.get(key) or []) if str(s).strip()]

    providers_cfg = cfg.get("providers") or {}
    out: list[str] = []
    for name in raw_list:
        if name not in valid:
            continue
        if external_only and name == "kenney":
            continue
        pc = providers_cfg.get(name) or {}
        if pc.get("enabled", True) is False and not sources:
            continue
        if name not in out:
            out.append(name)
    if not out:
        return ["freesound", "mixkit"] if external_only else ["kenney", "freesound", "mixkit", "pixabay"]
    return out


def _http_fetch(url: str, timeout: int = 45, tries: int = 3, headers: dict[str, str] | None = None) -> bytes:
    req_headers = {**_UA, **(headers or {})}
    last_exc: Exception | None = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers=req_headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code == 429:
                if attempt == tries - 1:
                    break
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                wait_s = float(retry_after) if (retry_after and retry_after.isdigit()) else (2.0 + attempt * 2.5)
                time.sleep(min(8.0, wait_s))
                continue
            if 400 <= exc.code < 500:
                break
            if attempt == tries - 1:
                break
            time.sleep(0.8 + attempt * 0.8)
        except Exception as exc:
            last_exc = exc
            if attempt == tries - 1:
                break
            time.sleep(0.8 + attempt * 0.8)
    raise OSError(f"HTTP fetch failed ({url}): {last_exc}")


def _slug(text: str, max_len: int = 42) -> str:
    return re.sub(r"[^\w]+", "-", text.strip().lower()).strip("-")[:max_len] or "sfx"


def _tokenize(text: str) -> set[str]:
    toks = re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", text.lower())
    out: set[str] = set()
    for t in toks:
        out.add(t)
        if re.match(r"^[\u4e00-\u9fff]{3,}$", t):
            for i in range(len(t) - 1):
                out.add(t[i : i + 2])
    return out


def _parse_duration_text(text: str) -> float:
    s = text.strip()
    if not s:
        return 0.0
    m = re.match(r"^(\d+):(\d+(?:\.\d+)?)$", s)
    if m:
        return round(int(m.group(1)) * 60.0 + float(m.group(2)), 2)
    try:
        return round(float(re.sub(r"[^0-9.]", "", s) or 0.0), 2)
    except ValueError:
        return 0.0


def _license_short(raw_license: str) -> str:
    s = raw_license.strip()
    if s in FS_LICENSE_SHORT:
        return FS_LICENSE_SHORT[s]
    low = s.lower()
    if "cc0" in low or "/zero/" in low or "creative commons 0" in low:
        return "CC0"
    if "noncommercial" in low or "by-nc" in low:
        return "BY-NC"
    if "attribution" in low or "/by/" in low or low == "by":
        return "BY"
    if "mixkit" in low:
        return "Mixkit Free"
    if "pixabay" in low:
        return "Pixabay Content License"
    return s or "?"


def _score_and_annotate_candidate(
    row: dict[str, Any],
    *,
    config: dict[str, Any],
    target_max_dur: float | None = None,
) -> dict[str, Any]:
    """应用 vibe-motion/sound 选材启发式：下载数 + 评分人数权重 + 描述质量识别 + 许可证商用校验 + 时长贴合。"""
    heur = config.get("selection_heuristics") or {}
    lofi_flags = [str(x).lower() for x in (heur.get("lofi_description_flags") or [])]
    pro_signals = [str(x).lower() for x in (heur.get("pro_recorder_signals") or [])]
    reject_lics = {str(x).upper() for x in (config.get("reject_licenses_in_commercial") or ["BY-NC"])}

    lic = _license_short(str(row.get("license", "?")))
    row["license"] = lic
    row["attribution_required"] = lic not in ("CC0", "Mixkit Free", "Pixabay Content License")
    row["commercial_safe"] = lic.upper() not in reject_lics and "NC" not in lic.upper()

    downloads = int(row.get("downloads") or 0)
    rating = row.get("rating")
    rating_count = int(row.get("rating_count") or 0)
    dur_sec = float(row.get("duration_sec") or 0.0)
    desc_low = f"{row.get('title', '')} {row.get('desc', '')}".lower()

    warnings: list[str] = []
    score = 0.0

    # 1. 下载量对数权重
    if downloads > 0:
        score += math.log1p(downloads) * 4.2
    elif row.get("provider") == "kenney":
        score += 36.0  # 本地 CC0 精选实录高基础置信
    elif row.get("provider") == "mixkit":
        score += 24.0

    # 2. 评分与投票人数（高投票数胜过少数满分：★4.4(380) > ★4.9(6)）
    if rating is not None and rating_count > 0:
        # Bayesian smoothed rating toward 3.8 with m=15 votes
        bayes = (float(rating) * rating_count + 3.8 * 15.0) / (rating_count + 15.0)
        score += bayes * 3.2 + math.log1p(rating_count) * 2.5

    # 3. 上传者描述信号
    for bad in lofi_flags:
        if bad in desc_low:
            warnings.append(f"lofi_desc:{bad}")
            score -= 18.0
            break
    for good in pro_signals:
        if good in desc_low:
            score += 4.5
            break

    # 4. 商业许可证安全
    if lic == "CC0":
        score += 5.0
    elif lic in ("Mixkit Free", "Pixabay Content License"):
        score += 3.5
    elif not row["commercial_safe"]:
        warnings.append(f"non_commercial:{lic}")
        score -= 25.0

    # 5. 时长贴合校验（避免 307s 飞船坠毁或 8.5s 火焰环境音挤掉 0.3s 动效）
    if dur_sec > 0.0:
        cap = target_max_dur if target_max_dur is not None else 4.0
        if dur_sec <= cap:
            score += 6.0
        elif dur_sec > cap * 2.5:
            warnings.append(f"long_duration:{dur_sec:.1f}s")
            score -= min(22.0, (dur_sec - cap) * 1.5)

    row["quality_score"] = round(score, 2)
    row["warnings"] = warnings
    return row


# =====================================================================
# 本地缓存索引（兼容 koubo-sfx 与 vibe-motion/sound 的 ~/.cache/sfx-sources）
# =====================================================================


def load_sfx_index(index_path: Path = _INDEX_PATH) -> dict[str, dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for p in (_LEGACY_VIBE_INDEX_PATH, index_path):
        if not p.is_file():
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                merged.update(data)
        except Exception:
            continue
    return merged


def save_sfx_index(rows: list[dict[str, Any]], index_path: Path = _INDEX_PATH) -> None:
    if not rows:
        return
    index_path.parent.mkdir(parents=True, exist_ok=True)
    idx: dict[str, dict[str, Any]] = {}
    if index_path.is_file():
        try:
            raw = json.loads(index_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                idx = raw
        except Exception:
            idx = {}
    for r in rows:
        if r.get("key"):
            idx[str(r["key"])] = r
    index_path.write_text(json.dumps(idx, ensure_ascii=False, indent=2), encoding="utf-8")


# =====================================================================
# 4 大音源适配器：Kenney(本地CC0) / Freesound(免Key+API) / Mixkit / Pixabay
# =====================================================================


def search_kenney_local(
    query: str,
    *,
    limit: int = 8,
    min_dur: float | None = None,
    max_dur: float | None = None,
    custom_dir: Path = ASSETS_AUDIO_CUSTOM_DIR,
    config: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """检索随仓内置的 23 类 CC0 Foley 实录（Kenney Interface/Impact/RPG Audio + Wikimedia）。"""
    cfg = config or load_sfx_source_config()
    slot_queries = cfg.get("slot_queries") or {}
    manifest_path = custom_dir / "sfx_manifest.json"
    manifest_items: dict[str, dict[str, Any]] = {}
    if manifest_path.is_file():
        try:
            loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                for item in loaded:
                    if isinstance(item, dict) and item.get("slot"):
                        manifest_items[str(item["slot"])] = item
        except Exception:
            pass

    q_low = query.strip().lower()
    _GENERIC_MODS = {"soft", "short", "fast", "clean", "subtle", "minimal", "light", "ui", "sound", "sfx", "audio", "effect"}
    raw_q_tokens = _tokenize(query)
    core_q_tokens = raw_q_tokens - _GENERIC_MODS
    q_tokens = core_q_tokens if core_q_tokens else raw_q_tokens
    scored: list[tuple[int, dict[str, Any]]] = []

    if not custom_dir.exists():
        return []

    for wav_path in sorted(custom_dir.iterdir()):
        if not wav_path.is_file() or wav_path.suffix.lower() not in _AUDIO_EXTS:
            continue
        slot = wav_path.stem
        if slot.startswith("bgm_"):
            continue
        meta = manifest_items.get(slot) or {}
        sq = slot_queries.get(slot) or {}
        searchable = " ".join([
            slot,
            slot.replace("_", " "),
            str(meta.get("title", "")),
            str(meta.get("source_pack", "")),
            str(sq.get("query", "")),
            " ".join(str(t) for t in (sq.get("tags") or [])),
        ])
        s_low = searchable.lower()
        s_tokens = _tokenize(searchable)
        overlap = len(q_tokens & s_tokens) * 3
        if q_low and q_low in s_low:
            overlap += 6
        if slot == q_low.replace(" ", "_"):
            overlap += 12
        if overlap <= 0:
            continue

        dur_sec = float(meta.get("duration_sec") or 0.0)
        if dur_sec <= 0.0:
            try:
                with wave.open(str(wav_path), "rb") as wf:
                    dur_sec = round(wf.getnframes() / max(1, wf.getframerate()), 3)
            except Exception:
                dur_sec = 0.0
        if min_dur is not None and dur_sec > 0 and dur_sec < min_dur:
            continue
        if max_dur is not None and dur_sec > 0 and dur_sec > max_dur:
            continue

        row = {
            "key": f"kn:{slot}",
            "provider": "kenney",
            "slot": slot,
            "title": f"{slot} ({meta.get('title', wav_path.name)})",
            "duration_sec": round(dur_sec, 3),
            "dur": f"{dur_sec:.2f}s" if dur_sec else "?",
            "author": str(meta.get("source_pack", "Kenney.nl")),
            "license": str(meta.get("license", "CC0")),
            "downloads": 0,
            "rating": None,
            "rating_count": 0,
            "stats": "local CC0 Foley",
            "desc": f"{meta.get('source_pack', 'Kenney CC0')} · {sq.get('query', slot)}",
            "preview": str(wav_path.resolve()),
            "url": str(wav_path.resolve()),
            "source_url": str(meta.get("source_url", "https://kenney.nl/assets/interface-sounds")),
            "match_score": overlap,
        }
        _score_and_annotate_candidate(row, config=cfg, target_max_dur=max_dur)
        row["quality_score"] = round(row["quality_score"] + overlap * 2.5, 2)
        scored.append((overlap, row))

    scored.sort(key=lambda pair: (-pair[0], -pair[1]["quality_score"], pair[1]["key"]))
    return [row for _, row in scored[:limit]]


def _parse_freesound_search_html(html_text: str) -> list[dict[str, Any]]:
    """解析 Freesound 搜索结果页 HTML（直接融合 vibe-motion/sound/scripts/sfx.py 核心提取逻辑）。"""
    rows: list[dict[str, Any]] = []
    for blk in html_text.split('class="bw-search__result"')[1:]:
        def _data(attr: str) -> str:
            m = re.search(rf'data-{attr}="([^"]*)"', blk)
            return m.group(1) if m else ""

        sid = _data("sound-id")
        if not sid:
            continue
        mp3_raw = _data("mp3")
        mp3_hq = mp3_raw.replace("-lq.mp3", "-hq.mp3") if mp3_raw else ""
        if not mp3_hq:
            continue

        lic_m = re.search(r'title="License:\s*([^"]+)"', blk)
        rt_m = re.search(r'aria-label="Average rating of ([\d.]+)"', blk)
        rn_m = re.search(r'bw-rating__count[^>]*>\((\d+)\)', blk)
        desc_m = re.search(r'<div class="max-h-60px[^"]*"\s*>\s*(.*?)\s*</div>', blk, re.S)

        user = _data("username")
        dl = int(_data("num-downloads") or 0)
        dur_sec = round(float(_data("duration") or 0.0), 2)
        rating_val = float(rt_m.group(1)) if rt_m else None
        rating_cnt = int(rn_m.group(1)) if rn_m else 0
        stats = f"↓{dl} ★{rating_val:.1f}({rating_cnt})" if (rating_val is not None and rating_cnt > 0) else f"↓{dl} ★-"
        desc = html.unescape(re.sub(r"<[^>]+>|\s+", " ", desc_m.group(1))).strip()[:110] if desc_m else ""
        lic = _license_short(lic_m.group(1) if lic_m else "?")

        rows.append({
            "key": f"fs:{sid}",
            "provider": "freesound",
            "sound_id": sid,
            "title": html.unescape(_data("title")),
            "duration_sec": dur_sec,
            "dur": f"{dur_sec:.1f}s",
            "author": user,
            "license": lic,
            "downloads": dl,
            "rating": rating_val,
            "rating_count": rating_cnt,
            "stats": stats,
            "desc": desc,
            "preview": mp3_hq,
            "url": mp3_hq,
            "source_url": f"https://freesound.org/s/{sid}/",
        })
    return rows


def _search_freesound_api(
    query: str,
    *,
    api_key: str,
    license_filter: str = "by",
    sort: str = "relevance",
    limit: int = 8,
    min_dur: float | None = None,
    max_dur: float | None = None,
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    sort_map = {
        "relevance": "score",
        "downloads": "downloads_desc",
        "rating": "rating_desc",
        "short": "duration_asc",
    }
    filters: list[str] = []
    if FS_LICENSE_FILTERS.get(license_filter):
        filters.append(f"license:{FS_LICENSE_FILTERS[license_filter]}")
    if min_dur is not None or max_dur is not None:
        lo = f"{min_dur:.2f}" if min_dur is not None else "0"
        hi = f"{max_dur:.2f}" if max_dur is not None else "*"
        filters.append(f"duration:[{lo} TO {hi}]")

    params: dict[str, Any] = {
        "query": query,
        "page_size": max(limit * 3, 24),
        "sort": sort_map.get(sort, "score"),
        "fields": "id,name,duration,license,username,url,previews,num_downloads,avg_rating,num_ratings,description",
    }
    if filters:
        params["filter"] = " ".join(filters)

    raw = _http_fetch(
        "https://freesound.org/apiv2/search/text/?" + urllib.parse.urlencode(params),
        timeout=30,
        tries=2,
        headers={"Authorization": f"Token {api_key}"},
    )
    data = json.loads(raw.decode("utf-8"))
    rows: list[dict[str, Any]] = []
    for item in data.get("results") or []:
        sid = str(item.get("id") or "")
        mp3_hq = str((item.get("previews") or {}).get("preview-hq-mp3") or "")
        if not sid or not mp3_hq:
            continue
        dur_sec = round(float(item.get("duration") or 0.0), 2)
        dl = int(item.get("num_downloads") or 0)
        rt = float(item.get("avg_rating") or 0.0) if item.get("avg_rating") else None
        rn = int(item.get("num_ratings") or 0)
        stats = f"↓{dl} ★{rt:.1f}({rn})" if (rt is not None and rn > 0) else f"↓{dl} ★-"
        desc = re.sub(r"\s+", " ", str(item.get("description") or "")).strip()[:110]
        row = {
            "key": f"fs:{sid}",
            "provider": "freesound",
            "sound_id": sid,
            "title": str(item.get("name") or sid),
            "duration_sec": dur_sec,
            "dur": f"{dur_sec:.1f}s",
            "author": str(item.get("username") or ""),
            "license": _license_short(str(item.get("license") or "?")),
            "downloads": dl,
            "rating": rt,
            "rating_count": rn,
            "stats": stats,
            "desc": desc,
            "preview": mp3_hq,
            "url": mp3_hq,
            "source_url": str(item.get("url") or f"https://freesound.org/s/{sid}/"),
        }
        _score_and_annotate_candidate(row, config=config, target_max_dur=max_dur)
        rows.append(row)
    if sort == "relevance":
        rows.sort(key=lambda r: (-r["downloads"], -r["quality_score"]))
    return rows[:limit]


def search_freesound(
    query: str,
    *,
    license_filter: str = "by",
    sort: str = "relevance",
    limit: int = 8,
    page: int = 1,
    pages: int = 3,
    min_dur: float | None = None,
    max_dur: float | None = None,
    config: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """检索 Freesound 音效：默认免 Key 并发多页拉取相关性结果后按下载量与口碑重排（支持 FREESOUND_API_KEY 兜底）。"""
    cfg = config or load_sfx_source_config()
    lic_key = license_filter if license_filter in FS_LICENSE_FILTERS else "by"
    sort_key = sort if sort in FS_SORT_PARAMS else "relevance"

    q_params: dict[str, Any] = {"q": query, "s": FS_SORT_PARAMS[sort_key]}
    f_parts: list[str] = []
    if FS_LICENSE_FILTERS[lic_key]:
        f_parts.append("license:" + str(FS_LICENSE_FILTERS[lic_key]))
    if min_dur is not None or max_dur is not None:
        lo = f"{min_dur:.2f}" if min_dur is not None else "0"
        hi = f"{max_dur:.2f}" if max_dur is not None else "*"
        f_parts.append(f"duration:[{lo} TO {hi}]")
    if f_parts:
        q_params["f"] = " ".join(f_parts)

    page_nums = list(range(max(1, page), max(1, page) + max(1, min(pages, 5))))

    def _fetch_page_safe(pnum: int) -> tuple[str | None, Exception | None]:
        url = "https://freesound.org/search/?" + urllib.parse.urlencode({**q_params, "page": pnum})
        try:
            return _http_fetch(url, timeout=35, tries=2).decode("utf-8", "ignore"), None
        except Exception as exc:
            return None, exc

    htmls: list[str] = []
    page_errors: list[Exception] = []
    # 单页直接同步请求，多页限流并发 <= 2 避免触发 Freesound 429 频控；部分页成功即继续解析
    if len(page_nums) == 1:
        body, err = _fetch_page_safe(page_nums[0])
        if body:
            htmls.append(body)
        elif err:
            page_errors.append(err)
    else:
        with ThreadPoolExecutor(max_workers=min(2, len(page_nums))) as ex:
            for body, err in ex.map(_fetch_page_safe, page_nums):
                if body:
                    htmls.append(body)
                elif err:
                    page_errors.append(err)

    if not htmls:
        api_key = _load_env_secret("FREESOUND_API_KEY")
        if api_key:
            return _search_freesound_api(
                query,
                api_key=api_key,
                license_filter=lic_key,
                sort=sort_key,
                limit=limit,
                min_dur=min_dur,
                max_dur=max_dur,
                config=cfg,
            )
        raise page_errors[0] if page_errors else OSError("Freesound search returned no pages")

    seen: set[str] = set()
    rows: list[dict[str, Any]] = []
    for h_txt in htmls:
        for row in _parse_freesound_search_html(h_txt):
            if row["key"] in seen:
                continue
            seen.add(row["key"])
            dur = float(row["duration_sec"])
            if min_dur is not None and dur < min_dur:
                continue
            if max_dur is not None and dur > max_dur:
                continue
            _score_and_annotate_candidate(row, config=cfg, target_max_dur=max_dur)
            rows.append(row)

    if sort_key == "relevance":
        # 保留 vibe-motion/sound 的核心逻辑：先抓相关性前 K 页，再按下载数与描述质量重排
        rows.sort(key=lambda r: (1 if r["warnings"] else 0, -r["downloads"], -r["quality_score"]))
    elif sort_key == "downloads":
        rows.sort(key=lambda r: -r["downloads"])
    elif sort_key == "rating":
        rows.sort(key=lambda r: -r["quality_score"])
    elif sort_key == "short":
        rows.sort(key=lambda r: (r["duration_sec"], -r["downloads"]))

    return rows[:limit]


def _parse_mixkit_search_html(html_text: str) -> list[dict[str, Any]]:
    """解析 Mixkit 免费音效页卡片列表，提取标题、时长与直链 MP3。"""
    rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for blk in html_text.split("item-grid__item")[1:]:
        mp3_m = re.search(r'https://assets\.mixkit\.co/active_storage/sfx/(\d+)/[^"\'\s]+\.mp3', blk)
        if not mp3_m:
            continue
        mid = mp3_m.group(1)
        if mid in seen_ids:
            continue
        seen_ids.add(mid)
        mp3_url = mp3_m.group(0)
        title_m = re.search(r'item-grid-card__title[^>]*>(.*?)</', blk, re.S)
        dur_m = re.search(r'duration[^>]*>(.*?)</', blk, re.S)
        desc_m = re.search(r'item-grid-card__description[^>]*>(.*?)</', blk, re.S)
        title = html.unescape(re.sub(r"<[^>]+>|\s+", " ", title_m.group(1))).strip() if title_m else f"Mixkit SFX {mid}"
        dur_raw = re.sub(r"<[^>]+>|\s+", "", dur_m.group(1)) if dur_m else ""
        dur_sec = _parse_duration_text(dur_raw)
        desc = html.unescape(re.sub(r"<[^>]+>|\s+", " ", desc_m.group(1))).strip()[:110] if desc_m else ""
        rows.append({
            "key": f"mk:{mid}",
            "provider": "mixkit",
            "sound_id": mid,
            "title": title,
            "duration_sec": dur_sec,
            "dur": f"{dur_sec:.1f}s" if dur_sec else (dur_raw or "?"),
            "author": "Mixkit",
            "license": "Mixkit Free",
            "downloads": 0,
            "rating": None,
            "rating_count": 0,
            "stats": "Mixkit Free",
            "desc": desc or "Mixkit royalty-free studio sound effect",
            "preview": mp3_url,
            "url": mp3_url,
            "source_url": f"https://mixkit.co/free-sound-effects/discover/{urllib.parse.quote(_slug(title))}/",
        })
    return rows


def search_mixkit(
    query: str,
    *,
    limit: int = 8,
    min_dur: float | None = None,
    max_dur: float | None = None,
    config: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """免 Key 检索 Mixkit 免费商用音效库（多词无命中时自动回退核心关键词再按语义重排）。"""
    cfg = config or load_sfx_source_config()
    q_slug = _slug(query, max_len=48)
    words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) >= 3]
    slug_candidates = [q_slug]
    # Mixkit 路径偏单词/短词，若词组无结果，补充核心词回退（优先末尾名词如 "button click" -> "click"）
    for w in reversed(words):
        if w not in slug_candidates and w not in ("soft", "short", "fast", "clean", "subtle", "minimal", "sound", "sfx"):
            slug_candidates.append(w)

    rows: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    q_tokens = _tokenize(query)

    for slug_try in slug_candidates[:3]:
        url = f"https://mixkit.co/free-sound-effects/discover/{urllib.parse.quote(slug_try)}/"
        try:
            body = _http_fetch(url, timeout=22, tries=2).decode("utf-8", "ignore")
        except Exception:
            continue
        parsed = _parse_mixkit_search_html(body)
        for row in parsed:
            if row["key"] in seen_keys:
                continue
            dur = float(row["duration_sec"])
            if min_dur is not None and dur > 0 and dur < min_dur:
                continue
            # Mixkit 页面时长仅精确到整秒（0:01 常包含 0.2s~0.9s 短音效），短上限时放行 1.0s 徽章
            eff_mk_max = max(max_dur, 1.0) if max_dur is not None else None
            if eff_mk_max is not None and dur > 0 and dur > eff_mk_max:
                continue
            seen_keys.add(row["key"])
            _score_and_annotate_candidate(row, config=cfg, target_max_dur=max_dur)
            overlap = len(q_tokens & _tokenize(f"{row['title']} {row['desc']}"))
            row["quality_score"] = round(row["quality_score"] + overlap * 4.0, 2)
            rows.append(row)
        if len(rows) >= limit:
            break

    rows.sort(key=lambda r: (-r["quality_score"], r["duration_sec"] or 99.0))
    return rows[:limit]


def search_pixabay_local(
    query: str,
    *,
    limit: int = 8,
    min_dur: float | None = None,
    max_dur: float | None = None,
    pixabay_dir: Path = ASSETS_AUDIO_PIXABAY_DIR,
    config: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """索引本地 assets/audio/pixabay/ 中用户自行存放的 Pixabay 音效（恪守 Cloudflare 403 边界，不绕过反爬）。"""
    cfg = config or load_sfx_source_config()
    if not pixabay_dir.is_dir():
        return []
    q_tokens = _tokenize(query)
    q_low = query.strip().lower()
    rows: list[dict[str, Any]] = []
    for p in sorted(pixabay_dir.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in _AUDIO_EXTS:
            continue
        searchable = f"{p.stem} {p.parent.name}".replace("_", " ").replace("-", " ")
        overlap = len(q_tokens & _tokenize(searchable))
        if q_low and q_low in searchable.lower():
            overlap += 4
        if overlap <= 0:
            continue
        row = {
            "key": f"px:{_slug(p.stem, 36)}",
            "provider": "pixabay",
            "title": p.stem,
            "duration_sec": 0.0,
            "dur": "?",
            "author": "Pixabay (local)",
            "license": "Pixabay Content License",
            "downloads": 0,
            "rating": None,
            "rating_count": 0,
            "stats": "Pixabay local",
            "desc": f"Local Pixabay SFX ({p.name})",
            "preview": str(p.resolve()),
            "url": str(p.resolve()),
            "source_url": "https://pixabay.com/sound-effects/",
            "match_score": overlap,
        }
        _score_and_annotate_candidate(row, config=cfg, target_max_dur=max_dur)
        row["quality_score"] = round(row["quality_score"] + overlap * 3.0, 2)
        rows.append(row)
    rows.sort(key=lambda r: -r["quality_score"])
    return rows[:limit]


# =====================================================================
# 统一多源搜索入口（按优先级配置聚合 + 缓存 index.json）
# =====================================================================


def search_sfx(
    query: str,
    *,
    sources: list[str] | str | None = None,
    external_only: bool = False,
    license_filter: str = "by",
    sort: str = "relevance",
    limit: int = 8,
    page: int = 1,
    pages: int = 3,
    min_dur: float | None = None,
    max_dur: float | None = None,
    aggregate: bool = True,
    save_cache: bool = True,
) -> dict[str, Any]:
    """按配置的音效库优先级（默认 Kenney -> Freesound -> Mixkit -> Pixabay）检索并排优候选音效。"""
    cfg = load_sfx_source_config()
    priority = resolve_source_priority(sources, external_only=external_only, config=cfg)

    all_rows: list[dict[str, Any]] = []
    source_status: dict[str, str] = {}
    errors: list[str] = []

    for prov in priority:
        if not aggregate and len(all_rows) >= limit:
            source_status[prov] = "skipped_quota_met"
            continue
        per_src_limit = limit if not aggregate else max(3, limit)
        try:
            if prov == "kenney":
                batch = search_kenney_local(query, limit=min(per_src_limit, 4), min_dur=min_dur, max_dur=max_dur, config=cfg)
                source_status[prov] = f"ok({len(batch)})"
            elif prov == "freesound":
                batch = search_freesound(
                    query,
                    license_filter=license_filter,
                    sort=sort,
                    limit=per_src_limit,
                    page=page,
                    pages=pages,
                    min_dur=min_dur,
                    max_dur=max_dur,
                    config=cfg,
                )
                source_status[prov] = f"ok({len(batch)})"
            elif prov == "mixkit":
                batch = search_mixkit(query, limit=min(per_src_limit, 6), min_dur=min_dur, max_dur=max_dur, config=cfg)
                source_status[prov] = f"ok({len(batch)})"
            elif prov == "pixabay":
                batch = search_pixabay_local(query, limit=min(per_src_limit, 4), min_dur=min_dur, max_dur=max_dur, config=cfg)
                source_status[prov] = f"ok_local({len(batch)})" if batch else "local_drop_only(cloudflare_403_respected)"
            else:
                batch = []
                source_status[prov] = "unsupported"
            all_rows.extend(batch)
        except Exception as exc:
            err_msg = f"{prov}: {exc}"
            errors.append(err_msg)
            source_status[prov] = f"error({type(exc).__name__})"

    # 按配置优先级微调排序，让高优先源且高口碑的结果靠前
    prio_rank = {name: i for i, name in enumerate(priority)}
    for r in all_rows:
        r["priority_rank"] = prio_rank.get(r.get("provider", ""), 99)

    if len(priority) == 1 and priority[0] == "freesound" and sort in ("downloads", "short"):
        final_rows = all_rows[:limit]
    else:
        all_rows.sort(
            key=lambda r: (
                1 if any(w.startswith("non_commercial") for w in (r.get("warnings") or [])) else 0,
                -(float(r.get("quality_score") or 0.0) - r["priority_rank"] * 1.5),
            )
        )
        final_rows = all_rows[:limit]

    if save_cache and final_rows:
        save_sfx_index(final_rows)

    return {
        "query": query,
        "priority": priority,
        "license_filter": license_filter,
        "sort": sort,
        "source_status": source_status,
        "count": len(final_rows),
        "candidates": final_rows,
        "errors": errors,
    }


# =====================================================================
# 声学包络与首尾静音质检（让 AI Agent 看懂音效的起音/峰值/尾音分布）
# =====================================================================


def _decode_stereo_f32(path: Path, target_sr: int = SAMPLE_RATE) -> np.ndarray:
    from .audio import _read_audio_stereo_f32

    return _read_audio_stereo_f32(path, target_sr)


def _write_pcm16_wav(path: Path, samples: np.ndarray, sample_rate: int = SAMPLE_RATE) -> None:
    from .audio import _write_stereo_wav

    _write_stereo_wav(path, samples, sample_rate)


def inspect_sfx_audio(audio_path: str | Path, silence_db: float = -45.0) -> dict[str, Any]:
    """用 FFmpeg + NumPy 深度检测音效文件的时长、前导静音、峰值时刻、尾音与 12 格能量包络。"""
    p = Path(audio_path).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"音效文件不存在: {p}")
    stereo = _decode_stereo_f32(p, SAMPLE_RATE)
    n = len(stereo)
    if n == 0:
        return {"file": str(p), "duration_sec": 0.0, "advice": ["空音频文件"]}

    mono = np.mean(stereo, axis=1).astype(np.float64)
    dur_sec = n / SAMPLE_RATE
    abs_m = np.abs(mono)
    peak_idx = int(np.argmax(abs_m))
    peak_val = float(abs_m[peak_idx])
    peak_db = round(20.0 * math.log10(max(peak_val, 1e-9)), 2)
    rms_val = float(np.sqrt(np.mean(mono * mono)))
    rms_db = round(20.0 * math.log10(max(rms_val, 1e-9)), 2)
    peak_time_sec = round(peak_idx / SAMPLE_RATE, 3)

    # 10ms 帧包络计算起音与尾音
    win = max(16, int(0.01 * SAMPLE_RATE))
    n_blk = max(1, n // win)
    blk_rms = np.sqrt(np.mean(mono[: n_blk * win].reshape(n_blk, win) ** 2, axis=1)) + 1e-12
    blk_db = 20.0 * np.log10(blk_rms)
    thr_db = max(silence_db, peak_db - 36.0)
    active_idx = np.where(blk_db >= thr_db)[0]

    if len(active_idx) > 0:
        onset_sec = round(int(active_idx[0]) * win / SAMPLE_RATE, 3)
        active_end_sec = round(min(dur_sec, (int(active_idx[-1]) + 1) * win / SAMPLE_RATE), 3)
        active_dur_sec = round(max(0.0, active_end_sec - onset_sec), 3)
        leading_silence_sec = onset_sec
        trailing_silence_sec = round(max(0.0, dur_sec - active_end_sec), 3)
        tail_sec = round(max(0.0, active_end_sec - peak_time_sec), 3)
        active_rms = float(np.sqrt(np.mean(blk_rms[active_idx] ** 2)))
        active_rms_db = round(20.0 * math.log10(max(active_rms, 1e-9)), 2)
    else:
        onset_sec = 0.0
        active_dur_sec = 0.0
        leading_silence_sec = round(dur_sec, 3)
        trailing_silence_sec = 0.0
        tail_sec = 0.0
        active_rms_db = -90.0

    # 12-bin ASCII 能量包络条，让 AI Agent 直观看到声音起止形态
    n_bins = 12
    edges = np.linspace(0, n, n_bins + 1, dtype=int)
    bin_vals: list[float] = []
    for i in range(n_bins):
        seg = mono[edges[i] : max(edges[i] + 1, edges[i + 1])]
        bin_vals.append(float(np.sqrt(np.mean(seg * seg))))
    bmax = max(bin_vals) or 1.0
    norm_bins = [round(v / bmax, 3) for v in bin_vals]
    spark = "".join(_SPARK_CHARS[min(len(_SPARK_CHARS) - 1, int(round(v * (len(_SPARK_CHARS) - 1))))] for v in norm_bins)

    # 频谱质心、立体声宽度 (Side/Mid) 与人声核心带 (200-3000Hz) 能量占比诊断
    mid = 0.5 * (stereo[:, 0] + stereo[:, 1]).astype(np.float64)
    side = 0.5 * (stereo[:, 0] - stereo[:, 1]).astype(np.float64)
    m_rms = float(np.sqrt(np.mean(mid * mid)) + 1e-12)
    s_rms = float(np.sqrt(np.mean(side * side)))
    stereo_width = round(s_rms / m_rms, 3)

    spec_mag = np.abs(np.fft.rfft(mono))
    spec_pow = spec_mag * spec_mag
    freqs = np.fft.rfftfreq(n, 1.0 / SAMPLE_RATE)
    tot_pow = float(np.sum(spec_pow) + 1e-12)
    centroid_hz = round(float(np.sum(freqs * spec_mag) / (np.sum(spec_mag) + 1e-12)), 1)
    vocal_core_ratio = round(float(np.sum(spec_pow[(freqs >= 200.0) & (freqs <= 3000.0)]) / tot_pow), 3)
    low_ratio = round(float(np.sum(spec_pow[freqs < 220.0]) / tot_pow), 3)
    hi_8k_ratio = round(float(np.sum(spec_pow[freqs > 8000.0]) / tot_pow), 3)
    peak_ratio = round(peak_time_sec / dur_sec, 3) if dur_sec > 1e-6 else 0.0

    # 自动归类三通道安全频段 (low / air / side)
    if low_ratio >= 0.45 or centroid_hz < 350.0:
        band = "low"
    elif stereo_width >= 0.22:
        band = "side"
    else:
        band = "air"

    advice: list[str] = []
    if leading_silence_sec >= 0.04:
        advice.append(f"存在 {leading_silence_sec:.2f}s 前导静音，建议开启去静音裁剪以精准对齐画面关键帧")
    if tail_sec >= 1.8:
        advice.append(f"尾音偏长 ({tail_sec:.2f}s)，更适合转场/章节定音而非高频短 UI 提示")
    if peak_db > -0.5:
        advice.append(f"峰值接近削波 ({peak_db:.1f} dBFS)，建议标准化压至 -6 dBFS")
    if hi_8k_ratio > 0.55 and centroid_hz > 7500.0:
        advice.append(f"极高频能量占比过高 (centroid={centroid_hz:.0f}Hz, >8kHz={hi_8k_ratio:.0%})，易沦为细嘶声，建议更换宽频录音")
    if vocal_core_ratio > 0.70 and stereo_width < 0.08:
        advice.append(f"单声道中频集中于人声核心带 (200-3kHz={vocal_core_ratio:.0%}, s/m={stereo_width:.2f})，混音时需启用 Haas 展宽与人声挖槽")
    if not advice:
        advice.append(f"包络干脆紧实（起音 {onset_sec:.2f}s / 峰值 {peak_time_sec:.2f}s / 质心 {centroid_hz:.0f}Hz / 宽 {stereo_width:.2f}），适合精准峰值对齐")

    return {
        "file": str(p),
        "duration_sec": round(dur_sec, 3),
        "leading_silence_sec": leading_silence_sec,
        "trailing_silence_sec": trailing_silence_sec,
        "onset_sec": onset_sec,
        "peak_time_sec": round(peak_idx / SAMPLE_RATE, 4),
        "peak_ratio": peak_ratio,
        "active_duration_sec": active_dur_sec,
        "tail_sec": tail_sec,
        "rms_db": rms_db,
        "active_rms_db": active_rms_db,
        "peak_db": peak_db,
        "crest_factor_db": round(peak_db - active_rms_db, 2),
        "centroid_hz": centroid_hz,
        "stereo_width": stereo_width,
        "vocal_core_ratio": vocal_core_ratio,
        "low_ratio": low_ratio,
        "hi_8k_ratio": hi_8k_ratio,
        "band": band,
        "clipped": peak_db >= -0.2,
        "energy_bins": norm_bins,
        "energy_sparkline": spark,
        "advice": advice,
    }


def validate_sfx_asset(audio_path: str | Path, slot_name: str = "") -> dict[str, Any]:
    """校验单个 SFX 资产声学健康度（重点拦截 12kHz 单声道伪 whoosh 与非反向 swoosh_reverse）。"""
    info = inspect_sfx_audio(audio_path)
    issues: list[str] = []
    sl = (slot_name or Path(audio_path).stem).lower()
    if sl in ("whoosh_cut", "air_slide_soft"):
        if not (250.0 <= info["centroid_hz"] <= 3800.0):
            issues.append(f"whoosh centroid {info['centroid_hz']}Hz out of wideband air range [250, 3800]Hz")
        if info["hi_8k_ratio"] > 0.35:
            issues.append(f"whoosh >8kHz hiss too high ({info['hi_8k_ratio']:.0%})")
        if info["stereo_width"] < 0.12:
            issues.append(f"whoosh stereo_width {info['stereo_width']:.3f} < 0.12 (too mono)")
        if info["duration_sec"] < 0.18:
            issues.append(f"whoosh duration {info['duration_sec']:.3f}s too short (<0.18s)")
    elif sl == "swoosh_reverse":
        if not (0.65 <= info["peak_ratio"] <= 0.92):
            issues.append(f"swoosh_reverse peak_ratio {info['peak_ratio']:.3f} not a true reverse swell [0.65, 0.92]")
        if info["centroid_hz"] > 4500.0 or info["hi_8k_ratio"] > 0.40:
            issues.append(f"swoosh_reverse centroid {info['centroid_hz']}Hz too shrill")
        if info["stereo_width"] < 0.12:
            issues.append(f"swoosh_reverse stereo_width {info['stereo_width']:.3f} < 0.12")
    elif sl == "card_snap_crisp":
        if info["duration_sec"] > 0.40:
            issues.append(f"card_snap_crisp duration {info['duration_sec']:.3f}s too long (>0.40s)")
    elif sl == "micro_pop_soft":
        if info["duration_sec"] > 0.30:
            issues.append(f"micro_pop_soft duration {info['duration_sec']:.3f}s too long (>0.30s)")
    return {"ok": len(issues) == 0, "slot": sl, "issues": issues, "inspect": info}


def refresh_sfx_manifest_metrics(custom_dir: Path = ASSETS_AUDIO_CUSTOM_DIR) -> list[dict[str, Any]]:
    """扫描 assets/audio/custom/*.wav 补全/刷新 sfx_manifest.json 中的 peak_time_sec / centroid_hz / stereo_width / band。"""
    manifest_path = custom_dir / "sfx_manifest.json"
    existing: dict[str, dict[str, Any]] = {}
    if manifest_path.is_file():
        try:
            for row in json.loads(manifest_path.read_text(encoding="utf-8")):
                if isinstance(row, dict) and row.get("slot"):
                    existing[str(row["slot"])] = dict(row)
        except Exception:
            existing = {}

    updated: list[dict[str, Any]] = []
    for wav_p in sorted(custom_dir.glob("*.wav")):
        if wav_p.stem.startswith("bgm_"):
            continue
        slot = wav_p.stem
        info = inspect_sfx_audio(wav_p)
        rec = dict(existing.get(slot) or {
            "slot": slot,
            "file": wav_p.name,
            "title": wav_p.name,
            "source_pack": "Custom CC0 Foley",
            "license": "CC0",
            "attribution_required": False,
        })
        rec.update({
            "slot": slot,
            "file": wav_p.name,
            "duration_sec": info["duration_sec"],
            "peak_time_sec": info["peak_time_sec"],
            "peak_ratio": info["peak_ratio"],
            "centroid_hz": info["centroid_hz"],
            "stereo_width": info["stereo_width"],
            "vocal_core_ratio": info["vocal_core_ratio"],
            "band": info["band"],
            "rms_db": info["rms_db"],
            "peak_db": info["peak_db"],
            "size_bytes": wav_p.stat().st_size,
        })
        updated.append(rec)

    updated.sort(key=lambda x: str(x.get("slot", "")))
    manifest_path.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return updated


def normalize_sfx_to_wav(
    src_path: str | Path,
    dst_wav: str | Path,
    *,
    trim_silence: bool = True,
    silence_threshold_db: float = -48.0,
    target_rms: float = 0.17,
    max_peak: float = 0.68,
    max_duration_sec: float | None = None,
) -> dict[str, Any]:
    """将任意格式音效标准化为 48kHz 立体声 WAV（可选裁掉前导/尾端死静音并标定响度与安全峰值）。"""
    src = Path(src_path).resolve()
    dst = Path(dst_wav).resolve()
    stereo = _decode_stereo_f32(src, SAMPLE_RATE).astype(np.float64)
    if len(stereo) == 0:
        raise ValueError(f"无法标准化空音频: {src}")

    if trim_silence:
        mono = np.mean(stereo, axis=1)
        win = max(16, int(0.005 * SAMPLE_RATE))
        n_blk = max(1, len(mono) // win)
        blk_rms = np.sqrt(np.mean(mono[: n_blk * win].reshape(n_blk, win) ** 2, axis=1)) + 1e-12
        peak_blk = float(np.max(blk_rms))
        thr_lin = max(10.0 ** (silence_threshold_db / 20.0), peak_blk * 0.012)
        active = np.where(blk_rms >= thr_lin)[0]
        if len(active) > 0:
            # 保留 5ms 瞬态字头与 35ms 自然衰减尾
            i0 = max(0, int(active[0]) * win - int(0.005 * SAMPLE_RATE))
            i1 = min(len(stereo), (int(active[-1]) + 1) * win + int(0.035 * SAMPLE_RATE))
            if i1 - i0 >= int(0.02 * SAMPLE_RATE):
                stereo = stereo[i0:i1]

    if max_duration_sec is not None and max_duration_sec > 0.05:
        cap_n = int(round(max_duration_sec * SAMPLE_RATE))
        if len(stereo) > cap_n:
            stereo = stereo[:cap_n]

    # 极短淡入淡出防爆音
    fi = min(len(stereo) // 8, int(0.002 * SAMPLE_RATE))
    fo = min(len(stereo) // 4, int(0.015 * SAMPLE_RATE))
    if fi > 1:
        stereo[:fi] *= np.linspace(0.0, 1.0, fi)[:, None]
    if fo > 1:
        stereo[-fo:] *= np.linspace(1.0, 0.0, fo)[:, None]

    # 有效发声段 RMS 标定 + 真峰安全天花板
    energy = np.mean(stereo * stereo, axis=1)
    peak_e = float(np.max(energy))
    active_e = energy[energy >= peak_e * 0.04] if peak_e > 1e-12 else energy
    cur_rms = float(np.sqrt(np.mean(active_e))) if len(active_e) > 0 else 1.0
    if cur_rms > 1e-6:
        stereo *= target_rms / cur_rms
    peak = float(np.max(np.abs(stereo))) or 1.0
    if peak > max_peak:
        stereo *= max_peak / peak

    _write_pcm16_wav(dst, stereo.astype(np.float32), SAMPLE_RATE)
    return inspect_sfx_audio(dst)


# =====================================================================
# 并发批量下载、标准化落盘与版权台账/全局槽位升级
# =====================================================================


def _update_sfx_credits(out_dir: Path, records: list[dict[str, Any]]) -> Path:
    credits_path = out_dir / "sfx_credits.json"
    existing: list[dict[str, Any]] = []
    if credits_path.is_file():
        try:
            loaded = json.loads(credits_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                existing = loaded
        except Exception:
            existing = []
    by_file = {str(item.get("file", "")): item for item in existing if isinstance(item, dict)}
    for rec in records:
        by_file[str(rec.get("file", ""))] = rec
    credits_path.write_text(
        json.dumps(list(by_file.values()), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return credits_path


def _promote_to_custom_slot(
    wav_path: Path,
    slot_name: str,
    meta: dict[str, Any],
    inspect_info: dict[str, Any],
    custom_dir: Path = ASSETS_AUDIO_CUSTOM_DIR,
) -> Path:
    clean_slot = re.sub(r"[^a-z0-9_]+", "_", slot_name.strip().lower()).strip("_")
    if not clean_slot:
        raise ValueError(f"非法槽位名称: {slot_name!r}")
    custom_dir.mkdir(parents=True, exist_ok=True)
    target_wav = custom_dir / f"{clean_slot}.wav"
    if wav_path.resolve() != target_wav.resolve():
        shutil.copy2(wav_path, target_wav)

    manifest_path = custom_dir / "sfx_manifest.json"
    items: list[dict[str, Any]] = []
    if manifest_path.is_file():
        try:
            loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                items = loaded
        except Exception:
            items = []

    new_rec = {
        "slot": clean_slot,
        "file": target_wav.name,
        "title": str(meta.get("title") or target_wav.name),
        "source_pack": f"{str(meta.get('provider', 'sfx')).title()} ({meta.get('key', clean_slot)})",
        "author": str(meta.get("author") or ""),
        "license": str(meta.get("license") or "CC0"),
        "attribution_required": bool(meta.get("attribution_required", False)),
        "source_url": str(meta.get("source_url") or meta.get("url") or ""),
        "duration_sec": inspect_info.get("duration_sec", 0.0),
        "peak_time_sec": inspect_info.get("peak_time_sec", 0.0),
        "peak_ratio": inspect_info.get("peak_ratio", 0.0),
        "centroid_hz": inspect_info.get("centroid_hz", 0.0),
        "stereo_width": inspect_info.get("stereo_width", 0.0),
        "vocal_core_ratio": inspect_info.get("vocal_core_ratio", 0.0),
        "band": inspect_info.get("band", "air"),
        "rms_db": inspect_info.get("rms_db", 0.0),
        "peak_db": inspect_info.get("peak_db", 0.0),
        "size_bytes": target_wav.stat().st_size,
    }
    replaced = False
    for i, it in enumerate(items):
        if isinstance(it, dict) and it.get("slot") == clean_slot:
            items[i] = new_rec
            replaced = True
            break
    if not replaced:
        items.append(new_rec)
    items.sort(key=lambda x: str(x.get("slot", "")))
    manifest_path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    return target_wav


def fetch_sfx_keys(
    keys: list[str],
    out_dir: str | Path,
    *,
    normalize: bool = True,
    trim_silence: bool = True,
    max_duration_sec: float | None = None,
    promote_slot: str | None = None,
    index_path: Path = _INDEX_PATH,
    custom_dir: Path = ASSETS_AUDIO_CUSTOM_DIR,
) -> dict[str, Any]:
    """并发批量下载指定 key（fs:<id> / mk:<id> / kn:<slot> / px:<id>），可选标准化并登记版权清单。"""
    cfg = load_sfx_source_config()
    norm_cfg = cfg.get("normalize_defaults") or {}
    out_path = Path(out_dir).resolve()
    out_path.mkdir(parents=True, exist_ok=True)
    idx = load_sfx_index(index_path)

    def _download_one(key: str) -> dict[str, Any]:
        src_tag, sep, ref = key.partition(":")
        if not sep or src_tag not in ("fs", "mk", "kn", "px"):
            return {"key": key, "ok": False, "error": "仅支持 fs:<id> / mk:<id> / kn:<slot> / px:<id>"}

        rec = idx.get(key)
        # 允许直接通过 kn:<slot> 命中本地 custom 实录，无需先 search
        if not rec and src_tag == "kn":
            local_cand = custom_dir / f"{ref}.wav"
            if local_cand.is_file():
                rec = {
                    "key": key,
                    "provider": "kenney",
                    "title": ref,
                    "author": "Kenney.nl",
                    "license": "CC0",
                    "attribution_required": False,
                    "url": str(local_cand.resolve()),
                    "source_url": "https://kenney.nl/assets/interface-sounds",
                }
        if not rec:
            return {"key": key, "ok": False, "error": "索引中未找到该 key，请先执行 sfx search"}

        slug = _slug(str(rec.get("title") or ref), max_len=36)
        raw_url = str(rec.get("url") or "")
        is_local = not raw_url.startswith(("http://", "https://"))
        ext = Path(raw_url).suffix.lower() if is_local else (Path(urllib.parse.urlparse(raw_url).path).suffix.lower() or ".mp3")
        raw_dst = out_path / f"{src_tag}_{ref}_{slug}{ext}"

        if is_local:
            src_file = Path(raw_url)
            if not src_file.is_file():
                return {"key": key, "ok": False, "error": f"本地文件缺失: {src_file}"}
            if src_file.resolve() != raw_dst.resolve():
                shutil.copy2(src_file, raw_dst)
        else:
            if not raw_dst.is_file():
                tmp_dst = raw_dst.with_suffix(raw_dst.suffix + ".part")
                tmp_dst.write_bytes(_http_fetch(raw_url, timeout=180, tries=3))
                tmp_dst.replace(raw_dst)

        final_file = raw_dst
        if normalize:
            wav_dst = out_path / f"{src_tag}_{ref}_{slug}.wav"
            inspect_info = normalize_sfx_to_wav(
                raw_dst,
                wav_dst,
                trim_silence=trim_silence,
                silence_threshold_db=float(norm_cfg.get("silence_threshold_db", -48.0)),
                target_rms=float(norm_cfg.get("target_rms", 0.17)),
                max_peak=float(norm_cfg.get("max_peak", 0.68)),
                max_duration_sec=max_duration_sec,
            )
            if raw_dst.resolve() != wav_dst.resolve():
                raw_dst.unlink(missing_ok=True)
            final_file = wav_dst
        else:
            inspect_info = inspect_sfx_audio(raw_dst)

        lic = _license_short(str(rec.get("license") or "CC0"))
        author = str(rec.get("author") or "?")
        credit_note = f"credit {author} ({lic})" if lic not in ("CC0", "Mixkit Free", "Pixabay Content License") else None
        return {
            "key": key,
            "ok": True,
            "file": str(final_file),
            "filename": final_file.name,
            "provider": str(rec.get("provider") or src_tag),
            "title": str(rec.get("title") or ref),
            "author": author,
            "license": lic,
            "attribution_required": bool(credit_note),
            "credit_note": credit_note,
            "source_url": str(rec.get("source_url") or raw_url),
            "inspect": inspect_info,
        }

    def _safe(key: str) -> dict[str, Any]:
        try:
            return _download_one(key)
        except Exception as exc:
            return {"key": key, "ok": False, "error": str(exc)}

    workers = max(1, min(int(cfg.get("download_parallelism", 6)), len(keys) or 1))
    with ThreadPoolExecutor(max_workers=workers) as ex:
        results = list(ex.map(_safe, keys))

    ok_items = [r for r in results if r.get("ok")]
    credit_records = [
        {
            "key": r["key"],
            "file": r["filename"],
            "provider": r["provider"],
            "title": r["title"],
            "author": r["author"],
            "license": r["license"],
            "attribution_required": r["attribution_required"],
            "credit_note": r["credit_note"],
            "source_url": r["source_url"],
            "duration_sec": r["inspect"].get("duration_sec"),
            "energy_sparkline": r["inspect"].get("energy_sparkline"),
        }
        for r in ok_items
    ]
    credits_path = _update_sfx_credits(out_path, credit_records) if credit_records else None

    promoted_path: str | None = None
    if promote_slot and len(ok_items) == 1:
        item0 = ok_items[0]
        p_wav = _promote_to_custom_slot(
            Path(item0["file"]),
            promote_slot,
            item0,
            item0["inspect"],
            custom_dir=custom_dir,
        )
        promoted_path = str(p_wav)

    return {
        "out_dir": str(out_path),
        "credits_path": str(credits_path) if credits_path else None,
        "promoted_slot_path": promoted_path,
        "succeeded": len(ok_items),
        "failed": len(results) - len(ok_items),
        "items": results,
    }


# =====================================================================
# 动效动作 -> 英文关键词智能路由 & 音源总览
# =====================================================================


def resolve_motion_cue_query(cue_or_slot: str, config: dict[str, Any] | None = None) -> dict[str, Any]:
    """将中文动效描述或 36 类内置槽位名映射为高精度英文检索词与推荐时长上限。"""
    cfg = config or load_sfx_source_config()
    slot_queries: dict[str, dict[str, Any]] = cfg.get("slot_queries") or {}
    raw = cue_or_slot.strip()
    low = raw.lower()

    # 1. 直接命中 36 类槽位名
    if low in slot_queries:
        sq = slot_queries[low]
        return {
            "matched_slot": low,
            "query": str(sq["query"]),
            "max_dur": float(sq.get("max_dur", 1.5)),
            "reason": f"exact_slot:{low}",
        }

    # 2. 解析描述中显式指定的时长（如 "约 0.3 秒" / "0.5s"；放宽 2.5 倍以容忍原始录音前后静音，下载时再自动裁剪）
    explicit_dur: float | None = None
    dm = re.search(r"(\d+(?:\.\d+)?)\s*(?:秒|s\b|sec)", low)
    if dm:
        explicit_dur = round(max(0.4, float(dm.group(1)) * 2.5), 2)

    # 3. 匹配槽位双语标签（长复合词/明确动作词权重更高）
    q_tokens = _tokenize(raw)
    best_slot: str | None = None
    best_score = 0
    for slot_name, sq in slot_queries.items():
        tags = [str(t).lower() for t in (sq.get("tags") or [])]
        score = 0
        for tg in tags:
            if tg in low:
                score += 4 + len(tg)
            elif tg in q_tokens:
                score += 3 + len(tg)
        if score > best_score:
            best_score = score
            best_slot = slot_name

    if best_slot and best_score >= 3:
        sq = slot_queries[best_slot]
        return {
            "matched_slot": best_slot,
            "query": str(sq["query"]),
            "max_dur": explicit_dur or float(sq.get("max_dur", 1.5)),
            "reason": f"semantic_slot:{best_slot}(score={best_score})",
        }

    # 4. 已是英文查询词则直接保留
    en_words = re.findall(r"[a-zA-Z0-9]+", raw)
    if en_words and not re.search(r"[\u4e00-\u9fff]", raw):
        return {
            "matched_slot": None,
            "query": " ".join(en_words),
            "max_dur": explicit_dur or 2.0,
            "reason": "english_passthrough",
        }

    return {
        "matched_slot": "whoosh_cut",
        "query": "soft whoosh ui transition",
        "max_dur": explicit_dur or 1.2,
        "reason": "default_fallback",
    }


def get_sfx_sources_status(
    custom_dir: Path = ASSETS_AUDIO_CUSTOM_DIR,
    config_path: Path = ASSETS_AUDIO_SFX_CONFIG_PATH,
) -> dict[str, Any]:
    """返回 SFX 多源检索优先级配置、各库状态及 36 槽位实录覆盖率。"""
    cfg = load_sfx_source_config(config_path)
    slot_queries = cfg.get("slot_queries") or {}
    real_slots: list[str] = []
    if custom_dir.is_dir():
        for p in sorted(custom_dir.iterdir()):
            if p.is_file() and p.suffix.lower() in _AUDIO_EXTS and not p.stem.startswith("bgm_"):
                real_slots.append(p.stem)
    real_set = set(real_slots)
    synth_only_slots = sorted(s for s in slot_queries.keys() if s not in real_set)
    pixabay_local_cnt = (
        sum(1 for p in ASSETS_AUDIO_PIXABAY_DIR.rglob("*") if p.is_file() and p.suffix.lower() in _AUDIO_EXTS)
        if ASSETS_AUDIO_PIXABAY_DIR.is_dir()
        else 0
    )

    return {
        "config_path": str(config_path),
        "search_priority": resolve_source_priority(config=cfg),
        "external_search_priority": resolve_source_priority(external_only=True, config=cfg),
        "default_license": cfg.get("default_license", "by"),
        "providers": {
            "kenney": {
                "ready": len(real_slots) > 0,
                "mode": "local_cc0_pack",
                "count": len(real_slots),
            },
            "freesound": {
                "ready": True,
                "mode": "keyless_html+api_fallback" if _load_env_secret("FREESOUND_API_KEY") else "keyless_html",
                "api_key_set": bool(_load_env_secret("FREESOUND_API_KEY")),
            },
            "mixkit": {
                "ready": True,
                "mode": "keyless_html",
            },
            "pixabay": {
                "ready": pixabay_local_cnt > 0,
                "mode": "local_drop_only(cloudflare_403_respected)",
                "local_dir": str(ASSETS_AUDIO_PIXABAY_DIR),
                "count": pixabay_local_cnt,
            },
        },
        "total_slots": len(slot_queries),
        "real_foley_slots_count": len(real_slots),
        "synth_fallback_slots_count": len(synth_only_slots),
        "synth_fallback_slots": synth_only_slots,
    }


# =====================================================================
# 项目级一键自动配音闭环（autofill_project_sfx）
# =====================================================================


def _pick_best_clean_candidate(
    candidates: list[dict[str, Any]],
    *,
    used_keys: set[str],
    allow_by: bool = True,
) -> dict[str, Any] | None:
    """从候选中挑选商用安全、无低保真告警且未在同片重复使用的高分音效。"""
    for cand in candidates:
        key = str(cand.get("key") or "")
        if not key or key in used_keys:
            continue
        if not cand.get("commercial_safe", True):
            continue
        if not allow_by and cand.get("attribution_required", False):
            continue
        warns = cand.get("warnings") or []
        if any(w.startswith(("lofi_desc:", "non_commercial:")) for w in warns):
            continue
        return cand
    # 放宽一步：若全带轻警告（仅时长偏长），仍拒绝非商用与低保真
    for cand in candidates:
        key = str(cand.get("key") or "")
        if not key or key in used_keys:
            continue
        if not cand.get("commercial_safe", True):
            continue
        if not allow_by and cand.get("attribution_required", False):
            continue
        return cand
    return None


def autofill_project_sfx(
    project_dir: str | Path,
    *,
    sources: list[str] | str | None = None,
    license_filter: str = "cc0",
    bespoke: bool = False,
    max_clips: int = 6,
    bind: bool = True,
    dry_run: bool = False,
    custom_dir: Path = ASSETS_AUDIO_CUSTOM_DIR,
    index_path: Path = _INDEX_PATH,
) -> dict[str, Any]:
    """扫描项目分镜/匹配方案，自动检索、质检、标准化并绑定真实商用音效至 projects/<name>/assets/sfx/。

    自动处理三类需求：
    1. storyboard.json 中显式声明的 `sfx_query` / `query` / `"search:<关键词>"` 动态音效需求；
    2. 分镜或内容匹配方案引用但全局 `assets/audio/custom/` 尚未实录覆盖的槽位；
    3. 开启 `bespoke=True` 时，为当前视频的关键转折/重点槽位从外部库（Freesound/Mixkit）拉取专属差异化实录。
    """
    proj = Path(project_dir).resolve()
    sfx_dir = proj / "assets" / "sfx"
    sb_path = proj / "storyboard.json"
    match_path = proj / "content_match_plan.json"
    plan_path = proj / "storyboard_plan.json"

    cfg = load_sfx_source_config()
    slot_queries: dict[str, dict[str, Any]] = cfg.get("slot_queries") or {}
    real_global_slots = (
        {p.stem for p in custom_dir.iterdir() if p.is_file() and p.suffix.lower() in _AUDIO_EXTS and not p.stem.startswith("bgm_")}
        if custom_dir.is_dir()
        else set()
    )
    proj_local_slots = (
        {p.stem for p in sfx_dir.iterdir() if p.is_file() and p.suffix.lower() in _AUDIO_EXTS}
        if sfx_dir.is_dir()
        else set()
    )

    storyboard: dict[str, Any] | None = None
    source_doc = "none"
    if sb_path.is_file():
        storyboard = json.loads(sb_path.read_text(encoding="utf-8"))
        source_doc = "storyboard.json"

    tasks: list[dict[str, Any]] = []
    referenced_slots: list[str] = []

    def _file_already_exists(ref: str) -> bool:
        if not ref:
            return False
        p = Path(ref)
        return p.is_file() or (proj / ref).is_file() or (sfx_dir / ref).is_file()

    # 1. 解析 storyboard.json 中的显式 sfx_query / search: / 槽位引用
    if storyboard is not None:
        audio_cfg = storyboard.get("audio") or {}
        for c_idx, cue in enumerate(audio_cfg.get("sfx_cues") or []):
            if not isinstance(cue, dict):
                continue
            raw_path = str(cue.get("path") or cue.get("file") or "").strip()
            raw_name = str(cue.get("name") or cue.get("sfx") or "").strip()
            raw_query = str(cue.get("sfx_query") or cue.get("query") or "").strip()
            if not raw_query and raw_name.lower().startswith("search:"):
                raw_query = raw_name[7:].strip()

            if raw_query and not _file_already_exists(raw_path):
                routed = resolve_motion_cue_query(raw_query, config=cfg)
                tasks.append({
                    "kind": "cue_query",
                    "cue_index": c_idx,
                    "raw_cue": raw_query,
                    "query": routed["query"],
                    "max_dur": routed["max_dur"],
                    "slot_hint": routed.get("matched_slot"),
                    "external_only": False,
                    "target_slot_file": None,
                })
            elif raw_name and raw_name in slot_queries and raw_name not in referenced_slots:
                referenced_slots.append(raw_name)

            for l_idx, lay in enumerate(cue.get("layers") or []):
                if not isinstance(lay, dict):
                    continue
                l_raw_path = str(lay.get("path") or lay.get("file") or "").strip()
                l_raw_name = str(lay.get("name") or lay.get("sfx") or "").strip()
                l_raw_query = str(lay.get("sfx_query") or lay.get("query") or "").strip()
                if not l_raw_query and l_raw_name.lower().startswith("search:"):
                    l_raw_query = l_raw_name[7:].strip()

                if l_raw_query and not _file_already_exists(l_raw_path):
                    routed = resolve_motion_cue_query(l_raw_query, config=cfg)
                    tasks.append({
                        "kind": "layer_query",
                        "cue_index": c_idx,
                        "layer_index": l_idx,
                        "raw_cue": l_raw_query,
                        "query": routed["query"],
                        "max_dur": routed["max_dur"],
                        "slot_hint": routed.get("matched_slot"),
                        "external_only": False,
                        "target_slot_file": None,
                    })
                elif l_raw_name and l_raw_name in slot_queries and l_raw_name not in referenced_slots:
                    referenced_slots.append(l_raw_name)

        for s_idx, sc in enumerate(storyboard.get("scenes") or []):
            if not isinstance(sc, dict):
                continue
            sc_sfx = str(sc.get("sfx") or "").strip()
            sc_query = str(sc.get("sfx_query") or "").strip()
            if not sc_query and sc_sfx.lower().startswith("search:"):
                sc_query = sc_sfx[7:].strip()

            if sc_query and not _file_already_exists(sc_sfx):
                routed = resolve_motion_cue_query(sc_query, config=cfg)
                tasks.append({
                    "kind": "scene_query",
                    "scene_index": s_idx,
                    "raw_cue": sc_query,
                    "query": routed["query"],
                    "max_dur": routed["max_dur"],
                    "slot_hint": routed.get("matched_slot"),
                    "external_only": False,
                    "target_slot_file": None,
                })
            elif sc_sfx and sc_sfx in slot_queries and sc_sfx not in referenced_slots:
                referenced_slots.append(sc_sfx)
    elif match_path.is_file():
        source_doc = "content_match_plan.json"
        mdata = json.loads(match_path.read_text(encoding="utf-8"))
        for sl in mdata.get("slots") or []:
            sname = str(((sl.get("recommended_effect") or {}).get("sfx")) or "").strip()
            if sname and sname in slot_queries and sname not in referenced_slots:
                referenced_slots.append(sname)
    elif plan_path.is_file():
        source_doc = "storyboard_plan.json"
        pdata = json.loads(plan_path.read_text(encoding="utf-8"))
        for sh in pdata.get("shots") or []:
            for sname in re.findall(r"[a-z][a-z0-9_]+", str(sh.get("sfx") or "")):
                if sname in slot_queries and sname not in referenced_slots:
                    referenced_slots.append(sname)

    # 2. 检查引用槽位中是否还有未实录覆盖的槽位
    for slot_name in referenced_slots:
        if len(tasks) >= max_clips:
            break
        if slot_name not in real_global_slots and slot_name not in proj_local_slots:
            routed = resolve_motion_cue_query(slot_name, config=cfg)
            tasks.append({
                "kind": "missing_slot_upgrade",
                "raw_cue": slot_name,
                "query": routed["query"],
                "max_dur": routed["max_dur"],
                "slot_hint": slot_name,
                "external_only": True,
                "target_slot_file": slot_name,
            })

    # 3. 若开启 bespoke=True，为当前项目重点槽位拉取外部差异化专属实录（覆盖本项目 assets/sfx/<slot>.wav）
    if bespoke:
        already_targeted = {t.get("target_slot_file") for t in tasks if t.get("target_slot_file")}
        candidate_slots = referenced_slots or ["whoosh_cut", "soft_thud", "highlight_chime", "camera_shutter"]
        for slot_name in candidate_slots:
            if len(tasks) >= max_clips:
                break
            if slot_name in already_targeted or slot_name in proj_local_slots:
                continue
            routed = resolve_motion_cue_query(slot_name, config=cfg)
            tasks.append({
                "kind": "bespoke_slot",
                "raw_cue": slot_name,
                "query": routed["query"],
                "max_dur": routed["max_dur"],
                "slot_hint": slot_name,
                "external_only": True,
                "target_slot_file": slot_name,
            })
            already_targeted.add(slot_name)

    tasks = tasks[: max(1, int(max_clips))]
    allow_by = license_filter != "cc0"
    used_keys: set[str] = set()
    resolved_items: list[dict[str, Any]] = []
    errors: list[str] = []
    sb_modified = False

    if not dry_run and tasks:
        sfx_dir.mkdir(parents=True, exist_ok=True)

    for idx_t, task in enumerate(tasks):
        if idx_t > 0 and not dry_run:
            # 轻度节流，避免连续多条外网检索触发 Freesound 429
            time.sleep(0.6)
        try:
            s_res = search_sfx(
                task["query"],
                sources=sources,
                external_only=bool(task["external_only"]),
                license_filter=license_filter,
                sort="relevance",
                limit=6,
                pages=1,
                max_dur=float(task["max_dur"]),
                save_cache=True,
            )
        except Exception as exc:
            errors.append(f"{task['raw_cue']}: {exc}")
            continue

        pick = _pick_best_clean_candidate(s_res.get("candidates") or [], used_keys=used_keys, allow_by=allow_by)
        if not pick:
            errors.append(f"{task['raw_cue']}: 未找到符合商业许可与质检门槛的候选")
            continue

        used_keys.add(str(pick["key"]))
        entry: dict[str, Any] = {
            "kind": task["kind"],
            "raw_cue": task["raw_cue"],
            "query": task["query"],
            "chosen_key": pick["key"],
            "provider": pick["provider"],
            "title": pick["title"],
            "license": pick["license"],
            "stats": pick.get("stats", ""),
            "dry_run": dry_run,
        }

        if not dry_run:
            save_sfx_index([pick], index_path=index_path)
            dl = fetch_sfx_keys(
                [pick["key"]],
                sfx_dir,
                normalize=True,
                trim_silence=True,
                max_duration_sec=min(2.2, float(task["max_dur"]) * 1.2),
                index_path=index_path,
                custom_dir=custom_dir,
            )
            dl_item = (dl.get("items") or [{}])[0]
            if not dl_item.get("ok"):
                errors.append(f"{task['raw_cue']} ({pick['key']}): {dl_item.get('error')}")
                continue

            final_wav = Path(dl_item["file"])
            # 若是槽位级自动补齐/专属覆盖，重命名为 assets/sfx/<slot>.wav 让 audio.py 零改动自动生效，并同步更新版权清单
            if task.get("target_slot_file"):
                slot_wav = sfx_dir / f"{task['target_slot_file']}.wav"
                if final_wav.resolve() != slot_wav.resolve():
                    shutil.move(str(final_wav), str(slot_wav))
                    _update_sfx_credits(
                        sfx_dir,
                        [
                            {
                                "key": dl_item["key"],
                                "file": slot_wav.name,
                                "provider": dl_item["provider"],
                                "title": dl_item["title"],
                                "author": dl_item["author"],
                                "license": dl_item["license"],
                                "attribution_required": dl_item["attribution_required"],
                                "credit_note": dl_item.get("credit_note"),
                                "source_url": dl_item.get("source_url", ""),
                                "duration_sec": (dl_item.get("inspect") or {}).get("duration_sec"),
                                "energy_sparkline": (dl_item.get("inspect") or {}).get("energy_sparkline"),
                            }
                        ],
                    )
                final_wav = slot_wav

            rel_posix = final_wav.relative_to(proj).as_posix()
            entry["file"] = str(final_wav)
            entry["rel_path"] = rel_posix
            entry["inspect"] = dl_item.get("inspect") or {}
            entry["credit_note"] = dl_item.get("credit_note")

            # 将显式 sfx_query / search: 自动回写绑定至 storyboard.json
            if bind and storyboard is not None:
                if task["kind"] == "cue_query":
                    c_i = int(task["cue_index"])
                    cue_obj = (storyboard.get("audio") or {}).get("sfx_cues", [])[c_i]
                    cue_obj["path"] = rel_posix
                    if not cue_obj.get("name") or str(cue_obj.get("name", "")).lower().startswith("search:"):
                        cue_obj["name"] = final_wav.stem
                    sb_modified = True
                elif task["kind"] == "scene_query":
                    s_i = int(task["scene_index"])
                    sc_obj = (storyboard.get("scenes") or [])[s_i]
                    sc_obj["sfx"] = rel_posix
                    sb_modified = True
                elif task["kind"] == "layer_query":
                    c_i = int(task["cue_index"])
                    l_i = int(task["layer_index"])
                    cue_obj = (storyboard.get("audio") or {}).get("sfx_cues", [])[c_i]
                    layers_obj = cue_obj.get("layers") or []
                    if 0 <= l_i < len(layers_obj) and isinstance(layers_obj[l_i], dict):
                        layers_obj[l_i]["path"] = rel_posix
                        if not layers_obj[l_i].get("name") or str(layers_obj[l_i].get("name", "")).lower().startswith("search:"):
                            layers_obj[l_i]["name"] = final_wav.stem
                        sb_modified = True

        resolved_items.append(entry)

    backup_path: str | None = None
    if sb_modified and storyboard is not None and not dry_run:
        bak = proj / "storyboard.sfx_autofill.bak.json"
        if not bak.is_file():
            shutil.copy2(sb_path, bak)
        backup_path = str(bak)
        sb_path.write_text(json.dumps(storyboard, ensure_ascii=False, indent=2), encoding="utf-8")

    report: dict[str, Any] = {
        "project": proj.name,
        "source_doc": source_doc,
        "bespoke": bespoke,
        "license_filter": license_filter,
        "dry_run": dry_run,
        "global_real_slots_count": len(real_global_slots),
        "tasks_planned": len(tasks),
        "resolved_count": len(resolved_items),
        "storyboard_updated": sb_modified,
        "storyboard_backup": backup_path,
        "sfx_dir": str(sfx_dir),
        "items": resolved_items,
        "errors": errors,
    }
    if not dry_run:
        sfx_dir.mkdir(parents=True, exist_ok=True)
        rep_path = sfx_dir / "sfx_autofill_report.json"
        rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        report["report_path"] = str(rep_path)
    return report
