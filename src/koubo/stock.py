"""多源免费无版权 B-roll / 实景图 / 真视频 / 音效检索与本地素材池模块。

素材路由优先级（结合 b-roll-finder & chatmonteur 最佳实践）：
1. local：仓库共享本地行业空镜素材池 assets/broll_library/（零网络耗时、人工把关、跨项目复用）
2. pexels / pixabay：配置免费 PEXELS_API_KEY / PIXABAY_API_KEY（环境变量或 .env）自动优先拉取高清实拍视频与图片
3. openverse / wikimedia：完全免 Key 兜底（Openverse 商业可用图片；Wikimedia Commons 支持图片 + 免 Key 开源视频自动转码为静音 H.264 MP4）
4. yt-dlp（可选预留）：检测到本机已安装 yt-dlp 时支持按区间抓取公开实拍片段至 assets/raw/；未安装时不阻塞主流程
5. 熔断容错：单渠道失败 1 次立即切换下一渠道，连续外部失败 2 次快速终止不死磕
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from .config import ASSETS_BROLL_LIBRARY_DIR, ROOT_DIR, resolve_ffmpeg_binaries
from .probe import probe_video

_UA = {"User-Agent": "KouboVideoEditor/2.1 (https://github.com/ArtCog/chatmonteur-inspired)"}
_MIN_WIDTH = 1280
_TIMEOUT_IMAGE = 22
_TIMEOUT_VIDEO = 45
_MAX_VIDEO_BYTES = 50 * 1024 * 1024  # 单文件保护上限 50MB
_VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".ogv", ".avi", ".m4v"}
_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
_AUDIO_EXTS = {".mp3", ".wav", ".ogg"}


def _load_env_file(env_path: Path) -> dict[str, str]:
    vals: dict[str, str] = {}
    if not env_path.is_file():
        return vals
    for raw in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        vals[k.strip()] = v.strip().strip('"').strip("'")
    return vals


def get_secret(name: str) -> str:
    """优先读取环境变量，其次读取项目根目录 .env。"""
    val = os.environ.get(name, "").strip()
    if val:
        return val
    return _load_env_file(ROOT_DIR / ".env").get(name, "").strip()


def _slug(query: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "-", query.lower()).strip("-")[:60] or "query"


def _tokenize(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", text.lower())
    out: set[str] = set()
    for tok in tokens:
        out.add(tok)
        # 中文词同时拆二字片段以提升模糊召回
        if re.match(r"^[\u4e00-\u9fff]{3,}$", tok):
            for i in range(len(tok) - 1):
                out.add(tok[i : i + 2])
    return out


def _get_json(url: str, headers: dict[str, str] | None = None, timeout: int = _TIMEOUT_IMAGE) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={**_UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _download(
    url: str,
    out_dir: Path,
    stem: str,
    default_ext: str = ".jpg",
    timeout: int = _TIMEOUT_IMAGE,
    max_bytes: int = _MAX_VIDEO_BYTES,
) -> Path | None:
    parsed_ext = Path(urllib.parse.urlparse(url).path).suffix.lower()
    valid_exts = _IMAGE_EXTS | _VIDEO_EXTS | _AUDIO_EXTS
    ext = parsed_ext if parsed_ext in valid_exts else default_ext
    target = out_dir / f"{stem}{ext}"
    req = urllib.request.Request(url, headers=_UA)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            clen = resp.headers.get("Content-Length")
            if clen and clen.isdigit() and int(clen) > max_bytes:
                return None
            chunks: list[bytes] = []
            total = 0
            while True:
                buf = resp.read(65536)
                if not buf:
                    break
                total += len(buf)
                if total > max_bytes:
                    return None
                chunks.append(buf)
            data = b"".join(chunks)
        if len(data) < 2048:
            return None
        target.write_bytes(data)
    except Exception:
        return None
    return target


def _transcode_video_to_standard_mp4(raw_path: Path, out_mp4: Path, max_sec: float = 20.0) -> Path | None:
    """将下载的开源 WebM/OGV/MP4 视频统一静音转码为标准 H.264 MP4。"""
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    cmd = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-v",
        "error",
        "-i",
        str(raw_path),
        "-t",
        f"{max_sec:.2f}",
        "-an",
        "-vf",
        "fps=30,scale='min(1920,iw)':-2:flags=lanczos,pad=ceil(iw/2)*2:ceil(ih/2)*2",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "21",
        "-pix_fmt",
        "yuv420p",
        str(out_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True)
    if res.returncode != 0 or not out_mp4.is_file() or out_mp4.stat().st_size < 4096:
        return None
    return out_mp4


def _pexels_pick_video(files: list[dict[str, Any]], min_width: int = _MIN_WIDTH) -> str | None:
    ranked = sorted(files, key=lambda v: int(v.get("width") or 0))
    enough = [v for v in ranked if int(v.get("width") or 0) >= min_width]
    pick = enough[0] if enough else (ranked[-1] if ranked else None)
    return pick.get("link") if pick else None


def list_local_library_assets(kind: str = "all") -> list[dict[str, Any]]:
    """扫描全局共享素材池 assets/broll_library/，合并可选 index.json 元数据。"""
    if not ASSETS_BROLL_LIBRARY_DIR.exists():
        return []

    index_map: dict[str, dict[str, Any]] = {}
    idx_file = ASSETS_BROLL_LIBRARY_DIR / "index.json"
    if idx_file.is_file():
        try:
            raw_idx = json.loads(idx_file.read_text(encoding="utf-8"))
            items = raw_idx.get("assets", []) if isinstance(raw_idx, dict) else raw_idx
            for it in items:
                if isinstance(it, dict) and it.get("file"):
                    rel = str(it["file"]).replace("\\", "/").lstrip("./")
                    index_map[rel.lower()] = it
        except Exception:
            pass

    allowed_exts = (
        _VIDEO_EXTS
        if kind == "video"
        else (_IMAGE_EXTS if kind == "image" else (_AUDIO_EXTS if kind == "sfx" else (_VIDEO_EXTS | _IMAGE_EXTS)))
    )

    found: list[dict[str, Any]] = []
    for p in sorted(ASSETS_BROLL_LIBRARY_DIR.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in allowed_exts:
            continue
        rel = p.relative_to(ASSETS_BROLL_LIBRARY_DIR).as_posix()
        meta = index_map.get(rel.lower()) or {}
        tags = meta.get("tags") or []
        desc = str(meta.get("description", ""))
        searchable = " ".join([rel, p.stem, p.parent.name, desc, " ".join(str(t) for t in tags)])
        found.append({
            "path": p,
            "rel": rel,
            "kind": "video" if p.suffix.lower() in _VIDEO_EXTS else ("sfx" if p.suffix.lower() in _AUDIO_EXTS else "image"),
            "tags": tags,
            "description": desc,
            "license": str(meta.get("license", "local-owned")),
            "creator": str(meta.get("creator", "local-library")),
            "searchable": searchable,
        })
    return found


def has_video_sources_ready() -> dict[str, Any]:
    """检测当前环境是否具备高清视频 B-roll 来源（Pexels/Pixabay Key 或本地素材池视频）。"""
    has_pexels = bool(get_secret("PEXELS_API_KEY"))
    has_pixabay = bool(get_secret("PIXABAY_API_KEY"))
    local_videos = list_local_library_assets(kind="video")
    return {
        "has_api_key": has_pexels or has_pixabay,
        "has_pexels": has_pexels,
        "has_pixabay": has_pixabay,
        "local_video_count": len(local_videos),
        "has_ytdlp": bool(shutil.which("yt-dlp")),
        "ready_for_strict_video": has_pexels or has_pixabay or len(local_videos) > 0,
    }


def _fetch_local_library(
    query: str,
    kind: str,
    count: int,
    out_dir: Path,
    key: str = "",
    min_width: int = _MIN_WIDTH,
    raw_dir: Path | None = None,
) -> list[dict[str, Any]]:
    candidates = list_local_library_assets(kind=kind)
    if not candidates:
        return []

    q_tokens = _tokenize(query)
    scored: list[tuple[int, dict[str, Any]]] = []
    for item in candidates:
        item_tokens = _tokenize(item["searchable"])
        overlap = len(q_tokens & item_tokens)
        # 额外支持直接子串匹配
        if query.strip().lower() in item["searchable"].lower():
            overlap += 3
        if overlap > 0:
            scored.append((overlap, item))

    if not scored:
        return []
    scored.sort(key=lambda x: (-x[0], x[1]["rel"]))

    entries: list[dict[str, Any]] = []
    for idx, (score, item) in enumerate(scored[:count], start=1):
        src: Path = item["path"]
        dst = out_dir / f"local_{idx}_{src.name}"
        if not dst.is_file():
            shutil.copy2(src, dst)
        entry: dict[str, Any] = {
            "file": str(dst),
            "provider": "local",
            "license": item["license"],
            "creator": item["creator"],
            "source": str(src),
            "match_score": score,
            "attribution_required": False,
        }
        if kind == "video":
            try:
                vinfo = probe_video(dst)
                entry["width"] = int(vinfo["width"])
                entry["height"] = int(vinfo["height"])
                entry["duration_sec"] = round(float(vinfo["duration"]), 2)
            except Exception:
                pass
        entries.append(entry)
    return entries


def _fetch_openverse(
    query: str,
    kind: str,
    count: int,
    out_dir: Path,
    key: str = "",
    min_width: int = _MIN_WIDTH,
    raw_dir: Path | None = None,
) -> list[dict[str, Any]]:
    q = urllib.parse.urlencode({
        "q": query,
        "page_size": max(count * 2, 6),
        "license_type": "commercial",
    })
    data = _get_json(f"https://api.openverse.org/v1/images/?{q}")
    entries: list[dict[str, Any]] = []
    for r in data.get("results", []):
        if len(entries) >= count:
            break
        w = int(r.get("width") or 0)
        if w and w < 800:
            continue
        url = r.get("url")
        f = _download(url, out_dir, f"openverse_{len(entries) + 1}") if url else None
        if f:
            lic = str(r.get("license", "cc"))
            entries.append({
                "file": str(f),
                "provider": "openverse",
                "license": lic,
                "creator": r.get("creator", ""),
                "source": r.get("foreign_landing_url", ""),
                "width": w,
                "height": int(r.get("height") or 0),
                "attribution_required": not lic.lower().startswith(("cc0", "pdm")),
            })
    return entries


def _fetch_wikimedia(
    query: str,
    kind: str,
    count: int,
    out_dir: Path,
    key: str = "",
    min_width: int = _MIN_WIDTH,
    raw_dir: Path | None = None,
) -> list[dict[str, Any]]:
    if kind == "video":
        return _fetch_wikimedia_video(query, count, out_dir, raw_dir=raw_dir)

    q = urllib.parse.urlencode({
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": f"{query} filetype:bitmap",
        "gsrnamespace": "6",
        "gsrlimit": str(max(count * 3, 10)),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": "1600",
    })
    data = _get_json(f"https://commons.wikimedia.org/w/api.php?{q}")
    pages = (data.get("query") or {}).get("pages") or {}
    entries: list[dict[str, Any]] = []
    for page in pages.values():
        if len(entries) >= count:
            break
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        w = int(info.get("width") or 0)
        h = int(info.get("height") or 0)
        if w < 800 or h < 450:
            continue
        url = info.get("thumburl") or info.get("url")
        f = _download(url, out_dir, f"wikimedia_{len(entries) + 1}") if url else None
        if f:
            meta = info.get("extmetadata") or {}
            lic = (meta.get("LicenseShortName") or {}).get("value", "CC")
            entries.append({
                "file": str(f),
                "provider": "wikimedia",
                "license": str(lic),
                "creator": str((meta.get("Artist") or {}).get("value", ""))[:80],
                "source": info.get("descriptionurl", ""),
                "width": w,
                "height": h,
                "attribution_required": "cc0" not in str(lic).lower() and "public domain" not in str(lic).lower(),
            })
    return entries


def _fetch_wikimedia_video(
    query: str,
    count: int,
    out_dir: Path,
    raw_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """免 Key 从 Wikimedia Commons 拉取开源视频，并自动静音转码为标准 H.264 MP4。"""
    q = urllib.parse.urlencode({
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": f"{query} filetype:video",
        "gsrnamespace": "6",
        "gsrlimit": str(max(count * 4, 12)),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata|mediatype",
    })
    data = _get_json(f"https://commons.wikimedia.org/w/api.php?{q}", timeout=_TIMEOUT_VIDEO)
    pages = (data.get("query") or {}).get("pages") or {}
    cache_raw = raw_dir or (out_dir / "_raw")
    cache_raw.mkdir(parents=True, exist_ok=True)

    entries: list[dict[str, Any]] = []
    for page in pages.values():
        if len(entries) >= count:
            break
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        mime = str(info.get("mime") or "").lower()
        size_bytes = int(info.get("size") or 0)
        w = int(info.get("width") or 0)
        h = int(info.get("height") or 0)
        if not (mime.startswith("video/") or mime == "application/ogg"):
            continue
        if size_bytes > _MAX_VIDEO_BYTES:
            continue
        if w and w < 640:
            continue
        url = info.get("url")
        if not url:
            continue

        raw_file = _download(
            url,
            cache_raw,
            f"wikimedia_raw_{len(entries) + 1}",
            default_ext=".webm",
            timeout=_TIMEOUT_VIDEO,
            max_bytes=_MAX_VIDEO_BYTES,
        )
        if not raw_file:
            continue

        mp4_out = out_dir / f"wikimedia_vid_{len(entries) + 1}.mp4"
        converted = _transcode_video_to_standard_mp4(raw_file, mp4_out, max_sec=20.0)
        if not converted:
            continue

        try:
            vinfo = probe_video(converted)
            vw, vh, vdur = int(vinfo["width"]), int(vinfo["height"]), round(float(vinfo["duration"]), 2)
        except Exception:
            vw, vh, vdur = w, h, 0.0

        meta = info.get("extmetadata") or {}
        lic = (meta.get("LicenseShortName") or {}).get("value", "CC")
        entries.append({
            "file": str(converted),
            "raw_file": str(raw_file),
            "provider": "wikimedia",
            "license": str(lic),
            "creator": str((meta.get("Artist") or {}).get("value", ""))[:80],
            "source": info.get("descriptionurl", ""),
            "width": vw,
            "height": vh,
            "duration_sec": vdur,
            "attribution_required": "cc0" not in str(lic).lower() and "public domain" not in str(lic).lower(),
        })
    return entries


def _fetch_pexels(
    query: str,
    kind: str,
    count: int,
    out_dir: Path,
    key: str = "",
    min_width: int = _MIN_WIDTH,
    raw_dir: Path | None = None,
) -> list[dict[str, Any]]:
    base = "https://api.pexels.com/videos/search" if kind == "video" else "https://api.pexels.com/v1/search"
    q = urllib.parse.urlencode({"query": query, "per_page": count, "orientation": "landscape"})
    data = _get_json(f"{base}?{q}", headers={"Authorization": key}, timeout=_TIMEOUT_VIDEO if kind == "video" else _TIMEOUT_IMAGE)
    entries: list[dict[str, Any]] = []
    items = data.get("videos" if kind == "video" else "photos", [])[:count]
    for i, r in enumerate(items):
        if kind == "video":
            url = _pexels_pick_video(r.get("video_files", []), min_width)
            default_ext = ".mp4"
            t_out = _TIMEOUT_VIDEO
        else:
            url = (r.get("src") or {}).get("large2x") or (r.get("src") or {}).get("original")
            default_ext = ".jpg"
            t_out = _TIMEOUT_IMAGE
        f = _download(url, out_dir, f"pexels_{i + 1}", default_ext=default_ext, timeout=t_out) if url else None
        if f:
            entry: dict[str, Any] = {
                "file": str(f),
                "provider": "pexels",
                "license": "pexels",
                "creator": r.get("photographer") or (r.get("user") or {}).get("name", ""),
                "source": r.get("url", ""),
                "width": int(r.get("width") or 0),
                "height": int(r.get("height") or 0),
                "attribution_required": False,
            }
            if kind == "video":
                entry["duration_sec"] = round(float(r.get("duration") or 0), 2)
            entries.append(entry)
    return entries


def _fetch_pixabay(
    query: str,
    kind: str,
    count: int,
    out_dir: Path,
    key: str = "",
    min_width: int = _MIN_WIDTH,
    raw_dir: Path | None = None,
) -> list[dict[str, Any]]:
    base = "https://pixabay.com/api/videos/" if kind == "video" else "https://pixabay.com/api/"
    q = urllib.parse.urlencode({"key": key, "q": query, "per_page": count, "safesearch": "true"})
    data = _get_json(f"{base}?{q}", timeout=_TIMEOUT_VIDEO if kind == "video" else _TIMEOUT_IMAGE)
    entries: list[dict[str, Any]] = []
    for i, r in enumerate(data.get("hits", [])[:count]):
        if kind == "video":
            vids = r.get("videos") or {}
            url = (vids.get("large") or vids.get("medium") or {}).get("url")
            default_ext = ".mp4"
            t_out = _TIMEOUT_VIDEO
        else:
            url = r.get("largeImageURL")
            default_ext = ".jpg"
            t_out = _TIMEOUT_IMAGE
        f = _download(url, out_dir, f"pixabay_{i + 1}", default_ext=default_ext, timeout=t_out) if url else None
        if f:
            entry: dict[str, Any] = {
                "file": str(f),
                "provider": "pixabay",
                "license": "pixabay",
                "creator": r.get("user", ""),
                "source": r.get("pageURL", ""),
                "attribution_required": False,
            }
            if kind == "video":
                entry["duration_sec"] = round(float(r.get("duration") or 0), 2)
            entries.append(entry)
    return entries


def _fetch_freesound(
    query: str,
    kind: str,
    count: int,
    out_dir: Path,
    key: str = "",
    min_width: int = _MIN_WIDTH,
    raw_dir: Path | None = None,
) -> list[dict[str, Any]]:
    lic_filter = '"Creative Commons 0" OR "Attribution"'
    q = urllib.parse.urlencode({
        "query": query,
        "page_size": count,
        "sort": "rating_desc",
        "fields": "id,name,duration,license,username,url,previews",
        "filter": f"license:({lic_filter})",
    })
    data = _get_json(f"https://freesound.org/apiv2/search/text/?{q}", headers={"Authorization": f"Token {key}"})
    entries: list[dict[str, Any]] = []
    for i, r in enumerate(data.get("results", [])[:count]):
        url = (r.get("previews") or {}).get("preview-hq-mp3")
        f = _download(url, out_dir, f"freesound_{i + 1}", default_ext=".mp3") if url else None
        if f:
            lic = str(r.get("license", ""))
            entries.append({
                "file": str(f),
                "provider": "freesound",
                "license": lic,
                "creator": r.get("username", ""),
                "source": r.get("url", ""),
                "name": r.get("name", ""),
                "duration_sec": round(float(r.get("duration") or 0), 2),
                "attribution_required": "zero" not in lic.lower() and "/cc0" not in lic.lower(),
            })
    return entries


_FETCHERS = {
    "local": _fetch_local_library,
    "openverse": _fetch_openverse,
    "wikimedia": _fetch_wikimedia,
    "pexels": _fetch_pexels,
    "pixabay": _fetch_pixabay,
    "freesound": _fetch_freesound,
}


def available_providers(kind: str = "image", forced: str | None = None, include_local: bool = True) -> list[str]:
    order = {
        "image": (["local"] if include_local else []) + ["pexels", "pixabay", "openverse", "wikimedia"],
        "video": (["local"] if include_local else []) + ["pexels", "pixabay", "wikimedia"],
        "sfx": (["local"] if include_local else []) + ["freesound"],
    }.get(kind, [])
    if forced:
        order = [forced] if forced in order else []
    result: list[str] = []
    for p in order:
        if p == "local":
            if list_local_library_assets(kind=kind):
                result.append(p)
        elif p in ("openverse", "wikimedia") or bool(get_secret(f"{p.upper()}_API_KEY")):
            result.append(p)
    return result


def fetch_stock_assets(
    project_dir: str | Path,
    query: str,
    kind: str = "image",
    count: int = 4,
    provider: str | None = None,
    min_width: int = _MIN_WIDTH,
    max_external_failures: int = 2,
) -> dict[str, Any]:
    """拉取指定主题的 B-roll 候选素材并写入 manifest.json（带快速切换与 2 次失败熔断）。"""
    if kind not in ("image", "video", "sfx"):
        raise ValueError(f"不支持的素材类型 {kind!r}，可选: image / video / sfx")
    providers = available_providers(kind=kind, forced=provider)
    if not providers:
        raise RuntimeError(
            f"当前无可用 {kind} 素材源；可配置 .env 中的 PEXELS_API_KEY / PIXABAY_API_KEY，"
            "或向 assets/broll_library/ 放入本地空镜素材。"
        )

    proj = Path(project_dir).resolve()
    out_dir = proj / "assets" / "stock" / _slug(query)
    raw_dir = proj / "assets" / "raw" / _slug(query)
    out_dir.mkdir(parents=True, exist_ok=True)

    entries: list[dict[str, Any]] = []
    errors: list[str] = []
    ext_failures = 0

    for name in providers:
        try:
            entries = _FETCHERS[name](
                query,
                kind,
                max(1, min(int(count), 10)),
                out_dir,
                get_secret(f"{name.upper()}_API_KEY") if name not in ("local", "openverse", "wikimedia") else "",
                min_width,
                raw_dir,
            )
        except Exception as exc:
            errors.append(f"{name}: {exc}")
            if name != "local":
                ext_failures += 1
                if ext_failures >= max_external_failures:
                    break
            continue
        if entries:
            break
        if name != "local":
            ext_failures += 1
            if ext_failures >= max_external_failures:
                break

    if not entries:
        raise RuntimeError(
            f"未找到 {query!r} ({kind}) 候选素材（快速熔断已触发），已尝试 {providers}，错误: {'; '.join(errors) or '无命中'}"
        )

    manifest_path = out_dir / "manifest.json"
    payload = {"query": query, "kind": kind, "provider": entries[0]["provider"], "candidates": entries}
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "dir": str(out_dir),
        "manifest": str(manifest_path),
        "provider": entries[0]["provider"],
        "count": len(entries),
        "candidates": entries,
    }


def fetch_stock_batch(
    project_dir: str | Path,
    specs: list[dict[str, Any]],
) -> dict[str, Any]:
    """按来源批量拉取多组候选素材，单组失败不阻塞其余组。"""
    results: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    for sp in specs:
        q = str(sp.get("query", "")).strip()
        if not q:
            continue
        kind = str(sp.get("kind", "image"))
        count = int(sp.get("count", 4))
        prov = sp.get("provider")
        try:
            res = fetch_stock_assets(project_dir, query=q, kind=kind, count=count, provider=prov)
            results.append({"query": q, "kind": kind, **res})
        except Exception as exc:
            failures.append({"query": q, "kind": kind, "error": str(exc)})
    return {"succeeded": len(results), "failed": len(failures), "results": results, "failures": failures}


def fetch_public_clip_ytdlp(
    project_dir: str | Path,
    url: str,
    name: str = "public_clip",
    start_sec: float | None = None,
    end_sec: float | None = None,
) -> dict[str, Any]:
    """可选预留接口：若本机已安装 yt-dlp，则按区间拉取公开实拍视频并静音转码至 assets/raw/。"""
    ytdlp_bin = shutil.which("yt-dlp")
    if not ytdlp_bin:
        raise RuntimeError(
            "未检测到本机 yt-dlp 可执行文件（此为可选能力，未自动安装）。"
            "可自行安装 yt-dlp，或优先使用 assets/broll_library/ 本地素材池、Pexels/Pixabay 与 Wikimedia 视频源。"
        )
    proj = Path(project_dir).resolve()
    raw_dir = proj / "assets" / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    stem = _slug(name)
    out_tpl = str(raw_dir / f"{stem}_src.%(ext)s")

    cmd = [
        ytdlp_bin,
        "--no-playlist",
        "-f",
        "bestvideo[height<=1080][ext=mp4]/best[height<=1080]",
        "-o",
        out_tpl,
    ]
    if start_sec is not None and end_sec is not None and end_sec > start_sec:
        cmd += ["--download-sections", f"*{start_sec:.2f}-{end_sec:.2f}"]
    cmd.append(url)
    subprocess.run(cmd, check=True)

    matches = sorted(raw_dir.glob(f"{stem}_src.*"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not matches:
        raise RuntimeError(f"yt-dlp 下载未产出本地文件: {url}")
    raw_file = matches[0]
    mp4_out = raw_dir / f"{stem}.mp4"
    converted = _transcode_video_to_standard_mp4(raw_file, mp4_out, max_sec=30.0)
    if not converted:
        raise RuntimeError(f"yt-dlp 素材静音转码失败: {raw_file}")
    vinfo = probe_video(converted)
    return {
        "file": str(converted),
        "raw_file": str(raw_file),
        "provider": "yt-dlp",
        "source": url,
        "width": int(vinfo["width"]),
        "height": int(vinfo["height"]),
        "duration_sec": round(float(vinfo["duration"]), 2),
    }
