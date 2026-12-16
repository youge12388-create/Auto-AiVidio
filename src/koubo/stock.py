"""多源免费无版权 B-roll / 实景图 / 真视频 / 音效检索与本地素材池模块。

素材路由优先级（结合 b-roll-finder & chatmonteur 最佳实践）：
1. local：仓库共享本地行业空镜素材池 assets/broll_library/（零网络耗时、人工把关、跨项目复用）
2. pexels / pixabay：配置免费 PEXELS_API_KEY / PIXABAY_API_KEY（环境变量或 .env）自动优先拉取高清实拍视频与图片
3. openverse / wikimedia：完全免 Key 兜底（Openverse 商业可用图片；Wikimedia Commons 支持图片 + 免 Key 开源视频自动转码为静音 H.264 MP4）
4. yt-dlp（可选预留）：检测到本机已安装 yt-dlp 时支持按区间抓取公开实拍片段至 assets/raw/；未安装时不阻塞主流程
5. 熔断容错：单渠道失败 1 次立即切换下一渠道，连续外部失败 2 次快速终止不死磕
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image

from .config import ASSETS_BROLL_LIBRARY_DIR, ROOT_DIR, resolve_ffmpeg_binaries
from .probe import probe_video

DEFAULT_BROLL_USAGE_LEDGER_PATH = ROOT_DIR / "cache" / "broll_usage_ledger.json"
DEFAULT_BROLL_COOLDOWN_PROJECTS = 4

_UA = {"User-Agent": "KouboVideoEditor/2.1 (https://github.com/ArtCog/chatmonteur-inspired)"}
_MIN_WIDTH = 1280
_FRAMED_MIN_WIDTH = 960
_TIMEOUT_IMAGE = 22
_TIMEOUT_VIDEO = 45
_MAX_VIDEO_BYTES = 50 * 1024 * 1024  # 单文件保护上限 50MB
_VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".ogv", ".avi", ".m4v"}
_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
_AUDIO_EXTS = {".mp3", ".wav", ".ogg"}


def _is_portrait_orientation(orientation: str = "landscape", is_portrait: bool = False) -> bool:
    if bool(is_portrait):
        return True
    return str(orientation or "").strip().lower() in {"portrait", "vertical", "9:16", "3:4"}


def _classify_video_resolution(
    width: int,
    height: int = 0,
    *,
    orientation: str = "landscape",
    is_portrait: bool = False,
) -> tuple[bool, bool]:
    """按项目画幅方向校验视频素材：横屏拒竖拍；竖屏放行短边 >=720 的竖拍，亦接受高清横屏作画框素材。"""
    w = int(width or 0)
    h = int(height or 0)
    if w <= 0:
        return False, False
    portrait_mode = _is_portrait_orientation(orientation, is_portrait)
    is_vertical = h > 0 and h >= w
    if portrait_mode:
        if is_vertical:
            short_side = min(w, h)
            if short_side < 720:
                return False, False
            return True, short_side < _FRAMED_MIN_WIDTH
        if w < _FRAMED_MIN_WIDTH:
            return False, False
        return True, w < _MIN_WIDTH
    if is_vertical:
        return False, False
    if w < _FRAMED_MIN_WIDTH:
        return False, False
    return True, (w < _MIN_WIDTH)


def classify_stock_resolution(
    width: int,
    height: int = 0,
    *,
    orientation: str = "landscape",
    is_portrait: bool = False,
    is_video: bool = False,
) -> tuple[bool, bool]:
    """分级校验外部素材宽度（B-5 规则）：>=1280 首选，960-1279 标记 framed_only，<960 拒收。"""
    if is_video:
        return _classify_video_resolution(width, height, orientation=orientation, is_portrait=is_portrait)
    w = int(width or 0)
    h = int(height or 0)
    if _is_portrait_orientation(orientation, is_portrait) and h > 0 and h >= w:
        short_side = min(w, h)
        if short_side < 720:
            return False, False
        return True, short_side < _FRAMED_MIN_WIDTH
    if w < _FRAMED_MIN_WIDTH:
        return False, False
    return True, (w < _MIN_WIDTH)


def validate_downloaded_image(path: Path, declared_w: int = 0, declared_h: int = 0) -> tuple[bool, int, int, bool]:
    """对下载后的图片使用 PIL 实测尺寸；低于 960px 自动删档拒收，960-1279 返回 framed_only=True。"""
    try:
        with Image.open(path) as im:
            w, h = im.size
    except Exception:
        path.unlink(missing_ok=True)
        return False, 0, 0, False
    accepted, framed_only = classify_stock_resolution(w, h)
    if not accepted or h < 450:
        path.unlink(missing_ok=True)
        return False, int(w), int(h), False
    return True, int(w), int(h), framed_only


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


def _pexels_pick_video(
    files: list[dict[str, Any]],
    min_width: int = _MIN_WIDTH,
    *,
    orientation: str = "landscape",
    is_portrait: bool = False,
) -> tuple[str | None, int, int]:
    if _is_portrait_orientation(orientation, is_portrait):
        def _dims(v: dict[str, Any]) -> tuple[int, int]:
            return int(v.get("width") or 0), int(v.get("height") or 0)

        portrait_files: list[dict[str, Any]] = []
        for v in files:
            w, h = _dims(v)
            if h >= w and w > 0 and min(w, h) >= 720:
                portrait_files.append(v)
        if portrait_files:
            portrait_files.sort(key=lambda v: min(_dims(v)))
            for thresh in (max(_FRAMED_MIN_WIDTH, min(int(min_width), _MIN_WIDTH)), _FRAMED_MIN_WIDTH, 720):
                for pick in portrait_files:
                    w, h = _dims(pick)
                    if min(w, h) >= thresh:
                        return pick.get("link"), w, h
    ranked = sorted(files, key=lambda v: int(v.get("width") or 0))
    enough = [v for v in ranked if int(v.get("width") or 0) >= max(_MIN_WIDTH, int(min_width))]
    if enough:
        pick = enough[0]
        return pick.get("link"), int(pick.get("width") or 0), int(pick.get("height") or 0)
    framed = [v for v in ranked if int(v.get("width") or 0) >= _FRAMED_MIN_WIDTH]
    if framed:
        pick = framed[-1]
        return pick.get("link"), int(pick.get("width") or 0), int(pick.get("height") or 0)
    return None, 0, 0


def is_library_asset_retired(meta: dict[str, Any] | None) -> bool:
    """判断本地共享素材索引条目是否已标记停用/排除（保留磁盘文件，可随时恢复）。"""
    if not isinstance(meta, dict):
        return False
    if bool(meta.get("retired")) or bool(meta.get("disabled")):
        return True
    return str(meta.get("status", "")).strip().lower() in {"retired", "disabled", "blocked"}


def get_retired_broll_hashes(library_dir: str | Path | None = None) -> dict[str, dict[str, str]]:
    """返回本地共享素材池 index.json 中所有已停用素材的 SHA-256 映射。"""
    base_dir = Path(library_dir) if library_dir else ASSETS_BROLL_LIBRARY_DIR
    idx_file = base_dir / "index.json"
    if not idx_file.is_file():
        return {}
    try:
        raw_idx = json.loads(idx_file.read_text(encoding="utf-8"))
    except Exception:
        return {}
    items = raw_idx.get("assets", []) if isinstance(raw_idx, dict) else raw_idx
    if not isinstance(items, list):
        return {}
    retired: dict[str, dict[str, str]] = {}
    for it in items:
        if not isinstance(it, dict) or not is_library_asset_retired(it):
            continue
        rel = str(it.get("file", "")).replace("\\", "/").lstrip("./")
        digest = str(it.get("sha256", "")).strip().lower()
        if not digest and rel:
            fp = base_dir / rel
            if fp.is_file():
                try:
                    digest = _sha256_path(fp).lower()
                except Exception:
                    digest = ""
        if digest:
            retired[digest] = {
                "file": rel or digest[:12],
                "reason": str(it.get("retired_reason", "")).strip() or "已在共享素材池 index.json 标记停用",
            }
    return retired


def get_library_broll_hashes(library_dir: str | Path | None = None) -> dict[str, str]:
    """返回共享空镜库 index.json 中所有已登记公共素材的 SHA-256 -> 相对路径映射（用于防止拷进 assets/own/ 伪装自有素材）。"""
    base_dir = Path(library_dir) if library_dir else ASSETS_BROLL_LIBRARY_DIR
    idx_file = base_dir / "index.json"
    if not idx_file.is_file():
        return {}
    try:
        raw_idx = json.loads(idx_file.read_text(encoding="utf-8"))
    except Exception:
        return {}
    items = raw_idx.get("assets", []) if isinstance(raw_idx, dict) else raw_idx
    if not isinstance(items, list):
        return {}
    known: dict[str, str] = {}
    for it in items:
        if not isinstance(it, dict):
            continue
        rel = str(it.get("file", "")).replace("\\", "/").lstrip("./")
        digest = str(it.get("sha256", "")).strip().lower()
        if not digest and rel:
            fp = base_dir / rel
            if fp.is_file():
                try:
                    digest = _sha256_path(fp).lower()
                except Exception:
                    digest = ""
        if digest:
            known[digest] = rel or digest[:12]
    return known


def get_library_broll_origins(library_dir: str | Path | None = None) -> dict[str, str]:
    """返回共享素材池 index.json 中每个 SHA-256 对应的首次入库项目 origin_project。"""
    base_dir = Path(library_dir) if library_dir else ASSETS_BROLL_LIBRARY_DIR
    idx_file = base_dir / "index.json"
    if not idx_file.is_file():
        return {}
    try:
        raw_idx = json.loads(idx_file.read_text(encoding="utf-8"))
    except Exception:
        return {}
    items = raw_idx.get("assets", []) if isinstance(raw_idx, dict) else raw_idx
    if not isinstance(items, list):
        return {}
    origins: dict[str, str] = {}
    for it in items:
        if not isinstance(it, dict):
            continue
        rel = str(it.get("file", "")).replace("\\", "/").lstrip("./")
        digest = str(it.get("sha256", "")).strip().lower()
        if not digest and rel:
            fp = base_dir / rel
            if fp.is_file():
                try:
                    digest = _sha256_path(fp).lower()
                except Exception:
                    digest = ""
        if digest:
            origins[digest] = str(it.get("origin_project") or "").strip()
    return origins


def list_local_library_assets(kind: str = "all", *, include_retired: bool = False) -> list[dict[str, Any]]:
    """扫描全局共享素材池 assets/broll_library/，合并可选 index.json 元数据（默认跳过 retired 停用条目）。"""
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
        retired = is_library_asset_retired(meta)
        if retired and not include_retired:
            continue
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
            "sha256": str(meta.get("sha256", "")).strip().lower(),
            "retired": retired,
            "retired_reason": str(meta.get("retired_reason", "")).strip(),
            "searchable": searchable,
        })
    return found


def get_recent_broll_usage(
    *,
    recent_n: int = DEFAULT_BROLL_COOLDOWN_PROJECTS,
    ledger_path: str | Path | None = None,
    exclude_project: str | None = None,
) -> dict[str, list[str]]:
    """返回最近 N 个非当前项目中已使用的 B-roll SHA-256 -> 项目名列表（由新到旧）。"""
    if recent_n <= 0:
        return {}
    path = Path(ledger_path) if ledger_path else DEFAULT_BROLL_USAGE_LEDGER_PATH
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    entries = raw.get("projects") if isinstance(raw, dict) else []
    if not isinstance(entries, list):
        return {}
    filtered = [
        e
        for e in entries
        if isinstance(e, dict) and (not exclude_project or str(e.get("project")) != str(exclude_project))
    ]
    recent = filtered[-int(recent_n) :]
    used: dict[str, list[str]] = {}
    for item in reversed(recent):
        pname = str(item.get("project") or "").strip() or "unknown"
        for h in set(str(x).strip().lower() for x in (item.get("hashes") or []) if str(x).strip()):
            used.setdefault(h, []).append(pname)
    return used


def has_video_sources_ready(
    *,
    exclude_project: str | None = None,
    ledger_path: str | Path | None = None,
    cooldown_projects: int = DEFAULT_BROLL_COOLDOWN_PROJECTS,
) -> dict[str, Any]:
    """检测当前环境是否具备高清视频 B-roll 来源（API Key 或本地未停用且不在冷却期内的视频）。"""
    has_pexels = bool(get_secret("PEXELS_API_KEY"))
    has_pixabay = bool(get_secret("PIXABAY_API_KEY"))
    all_local_videos = list_local_library_assets(kind="video", include_retired=True)
    active_videos = [v for v in all_local_videos if not v.get("retired")]
    recent_map = get_recent_broll_usage(
        recent_n=cooldown_projects,
        ledger_path=ledger_path,
        exclude_project=exclude_project,
    )
    fresh_videos = []
    for v in active_videos:
        digest = str(v.get("sha256") or "").lower()
        if not digest:
            try:
                digest = _sha256_path(v["path"]).lower()
            except Exception:
                digest = ""
        if not digest or digest not in recent_map:
            fresh_videos.append(v)
    return {
        "has_api_key": has_pexels or has_pixabay,
        "has_pexels": has_pexels,
        "has_pixabay": has_pixabay,
        "local_video_count": len(active_videos),
        "local_fresh_video_count": len(fresh_videos),
        "local_retired_video_count": len(all_local_videos) - len(active_videos),
        "has_ytdlp": bool(shutil.which("yt-dlp")),
        "ready_for_strict_video": has_pexels or has_pixabay or len(fresh_videos) > 0,
    }


def load_broll_usage_history(
    *,
    ledger_path: str | Path | None = None,
    window_projects: int = 6,
    exclude_project: str | None = None,
) -> dict[str, float]:
    """读取最近 N 个项目的跨片 B-roll 素材使用冷却权重（按 SHA-256 追踪，越近权重越高）。"""
    path = Path(ledger_path) if ledger_path else DEFAULT_BROLL_USAGE_LEDGER_PATH
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    entries = raw.get("projects") if isinstance(raw, dict) else []
    if not isinstance(entries, list):
        return {}

    filtered = [
        e
        for e in entries
        if isinstance(e, dict) and (not exclude_project or str(e.get("project")) != str(exclude_project))
    ]
    recent = filtered[-max(1, int(window_projects)) :]
    weights: dict[str, float] = {}
    total = len(recent)
    for rank, item in enumerate(recent):
        recency = 0.45 + 0.55 * ((rank + 1) / max(1, total))
        for h in set(str(x).strip().lower() for x in (item.get("hashes") or []) if str(x).strip()):
            weights[h] = round(weights.get(h, 0.0) + recency, 3)
    return weights


def record_project_broll_usage(
    project_name: str,
    media_items: list[str | Path],
    *,
    ledger_path: str | Path | None = None,
    max_entries: int = 30,
) -> Path:
    """将项目实际选用的素材 SHA-256 登记到跨片冷却账本（同项目幂等更新）。"""
    path = Path(ledger_path) if ledger_path else DEFAULT_BROLL_USAGE_LEDGER_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, Any] = {"version": 1, "projects": []}
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("projects"), list):
                data = loaded
        except Exception:
            pass

    hashes: set[str] = set()
    names: set[str] = set()
    for item in media_items:
        s = str(item or "").strip()
        if not s:
            continue
        if re.fullmatch(r"[0-9a-fA-F]{64}", s):
            hashes.add(s.lower())
        else:
            p = Path(s)
            if p.is_file():
                try:
                    hashes.add(_sha256_path(p).lower())
                    names.add(p.name)
                except Exception:
                    pass

    entries = [e for e in data["projects"] if isinstance(e, dict) and str(e.get("project")) != str(project_name)]
    if hashes:
        entries.append(
            {
                "project": str(project_name),
                "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "hashes": sorted(hashes),
                "files": sorted(names)[:30],
            }
        )
    data["projects"] = entries[-max(1, int(max_entries)) :]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def backfill_broll_usage_ledger(
    projects_dir: str | Path | None = None,
    *,
    ledger_path: str | Path | None = None,
    max_entries: int = 30,
) -> dict[str, Any]:
    """扫描历史项目 storyboard.json 实际用到的 media_clips，回填跨片素材冷却账本。"""
    proj_root = Path(projects_dir) if projects_dir is not None else (ROOT_DIR / "projects")
    path = Path(ledger_path) if ledger_path else DEFAULT_BROLL_USAGE_LEDGER_PATH
    if not proj_root.is_dir():
        return {"ledger_path": str(path), "scanned": 0, "recorded": 0, "projects": []}

    sb_files: list[tuple[float, Path]] = []
    for sb_fp in proj_root.glob("*/storyboard.json"):
        try:
            sb_files.append((sb_fp.stat().st_mtime, sb_fp))
        except Exception:
            continue
    sb_files.sort(key=lambda x: (x[0], x[1].parent.name))

    recorded: list[str] = []
    for _, sb_fp in sb_files:
        try:
            sb = json.loads(sb_fp.read_text(encoding="utf-8"))
        except Exception:
            continue
        proj = sb_fp.parent
        paths: list[Path] = []
        for clip in sb.get("media_clips") or []:
            if not isinstance(clip, dict):
                continue
            src = str(clip.get("src") or "").strip()
            if not src:
                continue
            cand = Path(src) if Path(src).is_absolute() else (proj / src)
            if cand.is_file():
                paths.append(cand)
        if paths:
            record_project_broll_usage(proj.name, paths, ledger_path=path, max_entries=max_entries)
            recorded.append(proj.name)

    return {
        "ledger_path": str(path),
        "scanned": len(sb_files),
        "recorded": len(recorded),
        "projects": recorded,
    }


def _fetch_local_library(
    query: str,
    kind: str,
    count: int,
    out_dir: Path,
    key: str = "",
    min_width: int = _MIN_WIDTH,
    raw_dir: Path | None = None,
    *,
    exclude_project: str | None = None,
    ledger_path: str | Path | None = None,
    cooldown_penalty: float = 2.5,
    fresh_only: bool = False,
    cooldown_projects: int = 0,
    min_eff_score: float | None = None,
    orientation: str = "landscape",
    is_portrait: bool = False,
) -> list[dict[str, Any]]:
    candidates = list_local_library_assets(kind=kind)
    if not candidates:
        return []

    usage_hist = load_broll_usage_history(ledger_path=ledger_path, exclude_project=exclude_project)
    recent_blocked = get_recent_broll_usage(
        recent_n=cooldown_projects,
        ledger_path=ledger_path,
        exclude_project=exclude_project,
    ) if cooldown_projects > 0 else {}
    q_tokens = _tokenize(query)
    scored: list[tuple[float, int, float, dict[str, Any]]] = []
    for item in candidates:
        if item.get("retired"):
            continue
        item_tokens = _tokenize(item["searchable"])
        overlap = len(q_tokens & item_tokens)
        # 额外支持直接子串匹配
        if query.strip().lower() in item["searchable"].lower():
            overlap += 3
        if overlap > 0:
            try:
                digest = _sha256_path(item["path"]).lower()
            except Exception:
                digest = ""
            recent_w = float(usage_hist.get(digest, 0.0)) if digest else 0.0
            if fresh_only and recent_w > 0.0:
                continue
            if digest and digest in recent_blocked:
                continue
            # 未近期用过的素材享新鲜优先，最近刚用过的显著降权；配置 min_eff_score 时过滤负分/弱相关素材
            eff_score = float(overlap) - recent_w * cooldown_penalty + (0.6 if recent_w == 0.0 else 0.0)
            if min_eff_score is not None and eff_score < float(min_eff_score):
                continue
            scored.append((eff_score, overlap, recent_w, item))

    if not scored:
        return []
    scored.sort(key=lambda x: (-x[0], -x[1], x[2], x[3]["rel"]))

    entries: list[dict[str, Any]] = []
    for idx, (eff_score, overlap, recent_w, item) in enumerate(scored[:count], start=1):
        src: Path = item["path"]
        vinfo_local: dict[str, Any] | None = None
        if kind == "video":
            try:
                vinfo_local = probe_video(src)
                vw_l, vh_l = int(vinfo_local.get("width") or 0), int(vinfo_local.get("height") or 0)
                if _is_portrait_orientation(orientation, is_portrait):
                    if vh_l >= vw_l and min(vw_l, vh_l) < 720:
                        continue
                elif vh_l > vw_l and vw_l > 0 and vh_l > 0:
                    continue
            except Exception:
                vinfo_local = None
        dst = out_dir / f"local_{idx}_{src.name}"
        if not dst.is_file():
            shutil.copy2(src, dst)
        entry: dict[str, Any] = {
            "file": str(dst),
            "provider": "local",
            "license": item["license"],
            "creator": item["creator"],
            "source": str(src),
            "match_score": overlap,
            "freshness_score": round(eff_score, 2),
            "recent_usage_weight": round(recent_w, 3),
            "attribution_required": False,
        }
        if kind == "video":
            if vinfo_local is None:
                try:
                    vinfo_local = probe_video(dst)
                except Exception:
                    vinfo_local = None
            if vinfo_local is not None:
                vw_e, vh_e = int(vinfo_local["width"]), int(vinfo_local["height"])
                entry["width"] = vw_e
                entry["height"] = vh_e
                entry["duration_sec"] = round(float(vinfo_local["duration"]), 2)
                ok_e, framed_e = _classify_video_resolution(
                    vw_e, vh_e, orientation=orientation, is_portrait=is_portrait
                )
                entry["framed_only"] = bool(framed_e) if ok_e else False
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
    orientation: str = "landscape",
    is_portrait: bool = False,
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
        if w and w < _FRAMED_MIN_WIDTH:
            continue
        url = r.get("url")
        f = _download(url, out_dir, f"openverse_{len(entries) + 1}") if url else None
        if f:
            ok, real_w, real_h, framed_only = validate_downloaded_image(f, w, int(r.get("height") or 0))
            if not ok:
                continue
            lic = str(r.get("license", "cc"))
            entries.append({
                "file": str(f),
                "provider": "openverse",
                "license": lic,
                "creator": r.get("creator", ""),
                "source": r.get("foreign_landing_url", ""),
                "width": real_w,
                "height": real_h,
                "framed_only": framed_only,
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
    orientation: str = "landscape",
    is_portrait: bool = False,
) -> list[dict[str, Any]]:
    if kind == "video":
        return _fetch_wikimedia_video(
            query, count, out_dir, raw_dir=raw_dir, orientation=orientation, is_portrait=is_portrait
        )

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
        if (w and w < _FRAMED_MIN_WIDTH) or (h and h < 450):
            continue
        url = info.get("thumburl") or info.get("url")
        f = _download(url, out_dir, f"wikimedia_{len(entries) + 1}") if url else None
        if f:
            ok, real_w, real_h, framed_only = validate_downloaded_image(f, w, h)
            if not ok:
                continue
            meta = info.get("extmetadata") or {}
            lic = (meta.get("LicenseShortName") or {}).get("value", "CC")
            entries.append({
                "file": str(f),
                "provider": "wikimedia",
                "license": str(lic),
                "creator": str((meta.get("Artist") or {}).get("value", ""))[:80],
                "source": info.get("descriptionurl", ""),
                "width": real_w,
                "height": real_h,
                "framed_only": framed_only,
                "attribution_required": "cc0" not in str(lic).lower() and "public domain" not in str(lic).lower(),
            })
    return entries


def _fetch_wikimedia_video(
    query: str,
    count: int,
    out_dir: Path,
    raw_dir: Path | None = None,
    *,
    orientation: str = "landscape",
    is_portrait: bool = False,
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
        if w and h:
            if _is_portrait_orientation(orientation, is_portrait):
                if h >= w:
                    if min(w, h) < 720:
                        continue
                elif w < _FRAMED_MIN_WIDTH:
                    continue
            elif h > w or w < _FRAMED_MIN_WIDTH:
                continue
        elif w and w < _FRAMED_MIN_WIDTH:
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
            converted.unlink(missing_ok=True)
            continue
        accepted, framed_only = classify_stock_resolution(
            vw, vh, orientation=orientation, is_portrait=is_portrait, is_video=True
        )
        if not accepted:
            converted.unlink(missing_ok=True)
            continue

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
            "framed_only": framed_only,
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
    orientation: str = "landscape",
    is_portrait: bool = False,
) -> list[dict[str, Any]]:
    base = "https://api.pexels.com/videos/search" if kind == "video" else "https://api.pexels.com/v1/search"
    orient_param = "portrait" if _is_portrait_orientation(orientation, is_portrait) else "landscape"
    q = urllib.parse.urlencode({"query": query, "per_page": count, "orientation": orient_param})
    data = _get_json(f"{base}?{q}", headers={"Authorization": key}, timeout=_TIMEOUT_VIDEO if kind == "video" else _TIMEOUT_IMAGE)
    entries: list[dict[str, Any]] = []
    items = data.get("videos" if kind == "video" else "photos", [])[:count]
    for i, r in enumerate(items):
        if kind == "video":
            url, pick_w, pick_h = _pexels_pick_video(
                r.get("video_files", []),
                min_width,
                orientation=orientation,
                is_portrait=is_portrait,
            )
            default_ext = ".mp4"
            t_out = _TIMEOUT_VIDEO
        else:
            url = (r.get("src") or {}).get("large2x") or (r.get("src") or {}).get("original")
            pick_w, pick_h = int(r.get("width") or 0), int(r.get("height") or 0)
            default_ext = ".jpg"
            t_out = _TIMEOUT_IMAGE
        f = _download(url, out_dir, f"pexels_{i + 1}", default_ext=default_ext, timeout=t_out) if url else None
        if f:
            if kind == "image":
                ok, real_w, real_h, framed_only = validate_downloaded_image(f, pick_w, pick_h)
                if not ok:
                    continue
            else:
                try:
                    vinfo = probe_video(f)
                    real_w, real_h = int(vinfo["width"]), int(vinfo["height"])
                except Exception:
                    real_w, real_h = pick_w, pick_h
                accepted, framed_only = classify_stock_resolution(
                    real_w, real_h, orientation=orientation, is_portrait=is_portrait, is_video=True
                )
                if not accepted:
                    f.unlink(missing_ok=True)
                    continue
            entry: dict[str, Any] = {
                "file": str(f),
                "provider": "pexels",
                "license": "pexels",
                "creator": r.get("photographer") or (r.get("user") or {}).get("name", ""),
                "source": r.get("url", ""),
                "width": real_w,
                "height": real_h,
                "framed_only": framed_only,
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
    orientation: str = "landscape",
    is_portrait: bool = False,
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
            if kind == "image":
                ok, real_w, real_h, framed_only = validate_downloaded_image(f)
                if not ok:
                    continue
            else:
                try:
                    vinfo = probe_video(f)
                    real_w, real_h = int(vinfo["width"]), int(vinfo["height"])
                except Exception:
                    real_w, real_h = 0, 0
                accepted, framed_only = classify_stock_resolution(
                    real_w, real_h, orientation=orientation, is_portrait=is_portrait, is_video=True
                )
                if not accepted:
                    f.unlink(missing_ok=True)
                    continue
            entry: dict[str, Any] = {
                "file": str(f),
                "provider": "pixabay",
                "license": "pixabay",
                "creator": r.get("user", ""),
                "source": r.get("pageURL", ""),
                "width": real_w,
                "height": real_h,
                "framed_only": framed_only,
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
    orientation: str = "landscape",
    is_portrait: bool = False,
) -> list[dict[str, Any]]:
    """使用融合后的 vibe-motion/sound 免 Key + API 混合检索器拉取 Freesound 音效（含下载数/评分/描述/许可）。"""
    from .sfx import fetch_sfx_keys, save_sfx_index, search_freesound

    rows = search_freesound(query, license_filter="by", sort="relevance", limit=count, pages=2)
    if not rows:
        return []
    save_sfx_index(rows)
    dl = fetch_sfx_keys([r["key"] for r in rows[:count]], out_dir, normalize=False)
    by_key = {r["key"]: r for r in rows}
    entries: list[dict[str, Any]] = []
    for item in dl.get("items") or []:
        if not item.get("ok"):
            continue
        src_meta = by_key.get(item["key"]) or {}
        entries.append({
            "file": item["file"],
            "provider": "freesound",
            "key": item["key"],
            "license": item["license"],
            "creator": item["author"],
            "source": item["source_url"],
            "name": item["title"],
            "stats": src_meta.get("stats", ""),
            "desc": src_meta.get("desc", ""),
            "duration_sec": item["inspect"].get("duration_sec", src_meta.get("duration_sec", 0.0)),
            "attribution_required": item["attribution_required"],
        })
    return entries


def _fetch_kenney_sfx(
    query: str,
    kind: str,
    count: int,
    out_dir: Path,
    key: str = "",
    min_width: int = _MIN_WIDTH,
    raw_dir: Path | None = None,
    orientation: str = "landscape",
    is_portrait: bool = False,
) -> list[dict[str, Any]]:
    if kind != "sfx":
        return []
    from .sfx import fetch_sfx_keys, save_sfx_index, search_kenney_local

    rows = search_kenney_local(query, limit=count)
    if not rows:
        return []
    save_sfx_index(rows)
    dl = fetch_sfx_keys([r["key"] for r in rows[:count]], out_dir, normalize=False)
    entries: list[dict[str, Any]] = []
    for item in dl.get("items") or []:
        if not item.get("ok"):
            continue
        entries.append({
            "file": item["file"],
            "provider": "kenney",
            "key": item["key"],
            "license": item["license"],
            "creator": item["author"],
            "source": item["source_url"],
            "name": item["title"],
            "duration_sec": item["inspect"].get("duration_sec", 0.0),
            "attribution_required": False,
        })
    return entries


def _fetch_mixkit_video(
    query: str,
    count: int,
    out_dir: Path,
    min_width: int = _MIN_WIDTH,
    raw_dir: Path | None = None,
    *,
    orientation: str = "landscape",
    is_portrait: bool = False,
) -> list[dict[str, Any]]:
    """免 Key 检索 Mixkit 免费商用高清实拍视频库（自动优先 1080p 横屏 MP4，静音标准化转码）。"""
    slug_main = _slug(query)
    words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) >= 3]
    slug_cands: list[str] = [slug_main]
    for w in words:
        if w not in slug_cands:
            slug_cands.append(w)

    video_ids: list[str] = []
    seen_ids: set[str] = set()
    id_titles: dict[str, str] = {}

    for sl in slug_cands[:3]:
        if len(video_ids) >= max(count * 3, 12):
            break
        url = f"https://mixkit.co/free-stock-video/discover/{urllib.parse.quote(sl)}/"
        try:
            req = urllib.request.Request(url, headers=_UA)
            with urllib.request.urlopen(req, timeout=20) as resp:
                body = resp.read().decode("utf-8", "ignore")
        except Exception:
            continue
        for m in re.finditer(r"https://assets\.mixkit\.co/videos/(\d+)/\1-(?:1080|720|360)\.mp4", body):
            vid_id = m.group(1)
            if vid_id not in seen_ids:
                seen_ids.add(vid_id)
                video_ids.append(vid_id)
                # 尝试提取附近英文标题
                win = body[max(0, m.start() - 320) : min(len(body), m.end() + 320)]
                tm = re.search(r'alt="([^"]{4,80})"', win) or re.search(r'title="([^"]{4,80})"', win)
                id_titles[vid_id] = tm.group(1).strip() if tm else f"Mixkit {sl} #{vid_id}"

    cache_raw = raw_dir or (out_dir / "_raw")
    cache_raw.mkdir(parents=True, exist_ok=True)
    entries: list[dict[str, Any]] = []
    for vid_id in video_ids:
        if len(entries) >= count:
            break
        dl_raw: Path | None = None
        picked_url = ""
        for res_tag in ("1080", "720"):
            cand_url = f"https://assets.mixkit.co/videos/{vid_id}/{vid_id}-{res_tag}.mp4"
            dl_raw = _download(cand_url, cache_raw, f"mixkit_{vid_id}_{res_tag}", default_ext=".mp4", timeout=_TIMEOUT_VIDEO)
            if dl_raw is not None:
                picked_url = cand_url
                break
        if dl_raw is None:
            continue
        try:
            info = probe_video(dl_raw)
        except Exception:
            dl_raw.unlink(missing_ok=True)
            continue
        vw, vh = int(info.get("width") or 0), int(info.get("height") or 0)
        if _is_portrait_orientation(orientation, is_portrait):
            if vh >= vw:
                if min(vw, vh) < 720:
                    dl_raw.unlink(missing_ok=True)
                    continue
                framed_flag = min(vw, vh) < _FRAMED_MIN_WIDTH
            else:
                if vw < max(_FRAMED_MIN_WIDTH, min(min_width, _MIN_WIDTH)):
                    dl_raw.unlink(missing_ok=True)
                    continue
                framed_flag = vw < _MIN_WIDTH
        else:
            if vw < max(_FRAMED_MIN_WIDTH, min(min_width, _MIN_WIDTH)) or vw < vh:
                dl_raw.unlink(missing_ok=True)
                continue
            framed_flag = vw < _MIN_WIDTH
        out_mp4 = out_dir / f"mixkit_vid_{vid_id}.mp4"
        std = _transcode_video_to_standard_mp4(dl_raw, out_mp4, max_sec=16.0)
        if std is None:
            continue
        try:
            std_info = probe_video(std)
        except Exception:
            std_info = info
        entries.append({
            "file": str(std),
            "provider": "mixkit",
            "license": "Mixkit Stock Video Free License",
            "creator": "Mixkit",
            "source": picked_url,
            "name": id_titles.get(vid_id, f"Mixkit #{vid_id}"),
            "width": int(std_info.get("width") or vw),
            "height": int(std_info.get("height") or vh),
            "duration_sec": round(float(std_info.get("duration") or info.get("duration") or 0.0), 2),
            "framed_only": framed_flag,
            "attribution_required": False,
        })
    return entries


def _fetch_mixkit_sfx(
    query: str,
    kind: str,
    count: int,
    out_dir: Path,
    key: str = "",
    min_width: int = _MIN_WIDTH,
    raw_dir: Path | None = None,
    orientation: str = "landscape",
    is_portrait: bool = False,
) -> list[dict[str, Any]]:
    if kind == "video":
        return _fetch_mixkit_video(
            query,
            count,
            out_dir,
            min_width=min_width,
            raw_dir=raw_dir,
            orientation=orientation,
            is_portrait=is_portrait,
        )
    if kind != "sfx":
        return []
    from .sfx import fetch_sfx_keys, save_sfx_index, search_mixkit

    rows = search_mixkit(query, limit=count)
    if not rows:
        return []
    save_sfx_index(rows)
    dl = fetch_sfx_keys([r["key"] for r in rows[:count]], out_dir, normalize=False)
    entries: list[dict[str, Any]] = []
    for item in dl.get("items") or []:
        if not item.get("ok"):
            continue
        entries.append({
            "file": item["file"],
            "provider": "mixkit",
            "key": item["key"],
            "license": item["license"],
            "creator": item["author"],
            "source": item["source_url"],
            "name": item["title"],
            "duration_sec": item["inspect"].get("duration_sec", 0.0),
            "attribution_required": False,
        })
    return entries


def _fetch_nasa(
    query: str,
    kind: str,
    count: int,
    out_dir: Path,
    key: str = "",
    min_width: int = _MIN_WIDTH,
    raw_dir: Path | None = None,
    orientation: str = "landscape",
    is_portrait: bool = False,
) -> list[dict[str, Any]]:
    """免 Key 从 NASA Images & Video 官方开放库拉取公共领域高清视频或实拍图片。"""
    if kind not in ("image", "video"):
        return []
    q = urllib.parse.urlencode({
        "q": query,
        "media_type": kind,
        "page_size": max(count * 3, 8),
    })
    t_out = _TIMEOUT_VIDEO if kind == "video" else _TIMEOUT_IMAGE
    data = _get_json(f"https://images-api.nasa.gov/search?{q}", timeout=t_out)
    items = ((data.get("collection") or {}).get("items") or [])
    cache_raw = raw_dir or (out_dir / "_raw")
    if kind == "video":
        cache_raw.mkdir(parents=True, exist_ok=True)

    entries: list[dict[str, Any]] = []
    for item in items:
        if len(entries) >= count:
            break
        meta_list = item.get("data") or []
        meta = meta_list[0] if meta_list else {}
        nasa_id = _slug(str(meta.get("nasa_id") or f"item_{len(entries)+1}"))
        title = str(meta.get("title") or "")
        creator = str(meta.get("center") or meta.get("photographer") or "NASA")

        if kind == "image":
            links = item.get("links") or []
            img_url = None
            for lk in links:
                href = str(lk.get("href") or "")
                if href.lower().endswith((".jpg", ".jpeg", ".png")):
                    img_url = href
                    break
            if not img_url:
                continue
            f = _download(img_url, out_dir, f"nasa_{len(entries) + 1}_{nasa_id[:24]}", default_ext=".jpg")
            if not f:
                continue
            ok, w, h, framed_only = validate_downloaded_image(f)
            if not ok:
                continue
            entries.append({
                "file": str(f),
                "provider": "nasa",
                "license": "Public Domain (NASA)",
                "creator": creator,
                "title": title,
                "source": img_url,
                "width": w,
                "height": h,
                "framed_only": framed_only,
                "attribution_required": False,
            })
        else:
            coll_href = str(item.get("href") or "")
            if not coll_href.startswith("http"):
                continue
            try:
                asset_urls = _get_json(coll_href, timeout=15)
            except Exception:
                continue
            if not isinstance(asset_urls, list):
                continue
            mp4_candidates = [
                str(u) for u in asset_urls
                if isinstance(u, str) and u.lower().endswith(".mp4") and "captions" not in u.lower()
            ]
            if not mp4_candidates:
                continue
            # 优先挑 medium / mobile / preview 720p-1080p，避免上百 MB 原始母带超时
            preferred = sorted(
                mp4_candidates,
                key=lambda u: (
                    0 if "~medium.mp4" in u.lower() else (1 if "~large.mp4" in u.lower() else (2 if "~orig.mp4" not in u.lower() else 3)),
                    len(u),
                ),
            )
            chosen_mp4 = None
            raw_file = None
            for cand_url in preferred[:2]:
                safe_url = urllib.parse.quote(cand_url, safe=":/?&=%~-._")
                raw_file = _download(
                    safe_url,
                    cache_raw,
                    f"nasa_raw_{len(entries) + 1}_{nasa_id[:20]}",
                    default_ext=".mp4",
                    timeout=_TIMEOUT_VIDEO,
                    max_bytes=_MAX_VIDEO_BYTES,
                )
                if raw_file:
                    chosen_mp4 = safe_url
                    break
            if not raw_file or not chosen_mp4:
                continue
            mp4_out = out_dir / f"nasa_vid_{len(entries) + 1}_{nasa_id[:20]}.mp4"
            converted = _transcode_video_to_standard_mp4(raw_file, mp4_out, max_sec=18.0)
            if not converted:
                continue
            try:
                vinfo = probe_video(converted)
                vw, vh, vdur = int(vinfo["width"]), int(vinfo["height"]), round(float(vinfo["duration"]), 2)
            except Exception:
                continue
            accepted, framed_only = classify_stock_resolution(
                vw, vh, orientation=orientation, is_portrait=is_portrait, is_video=True
            )
            if not accepted or vdur < 1.5:
                converted.unlink(missing_ok=True)
                continue
            entries.append({
                "file": str(converted),
                "raw_file": str(raw_file),
                "provider": "nasa",
                "license": "Public Domain (NASA)",
                "creator": creator,
                "title": title,
                "source": chosen_mp4,
                "width": vw,
                "height": vh,
                "framed_only": framed_only,
                "duration_sec": vdur,
                "attribution_required": False,
            })
    return entries


def _fetch_archive(
    query: str,
    kind: str,
    count: int,
    out_dir: Path,
    key: str = "",
    min_width: int = _MIN_WIDTH,
    raw_dir: Path | None = None,
    orientation: str = "landscape",
    is_portrait: bool = False,
) -> list[dict[str, Any]]:
    """免 Key 从 Internet Archive 开放媒体库检索轻量实拍 MP4 视频并标准化静音转码。"""
    if kind != "video":
        return []
    clean_q = re.sub(r"[^\w\s-]", " ", query).strip()
    if not clean_q:
        return []
    adv_q = f"mediatype:(movies) AND format:(MPEG4) AND ({clean_q})"
    params = urllib.parse.urlencode(
        [
            ("q", adv_q),
            ("fl[]", "identifier"),
            ("fl[]", "title"),
            ("fl[]", "creator"),
            ("fl[]", "licenseurl"),
            ("sort[]", "downloads desc"),
            ("rows", str(max(count * 4, 10))),
            ("output", "json"),
        ]
    )
    data = _get_json(f"https://archive.org/advancedsearch.php?{params}", timeout=20)
    docs = ((data.get("response") or {}).get("docs") or [])
    cache_raw = raw_dir or (out_dir / "_raw")
    cache_raw.mkdir(parents=True, exist_ok=True)

    entries: list[dict[str, Any]] = []
    for doc in docs:
        if len(entries) >= count:
            break
        ident = str(doc.get("identifier") or "").strip()
        if not ident:
            continue
        try:
            meta = _get_json(f"https://archive.org/metadata/{urllib.parse.quote(ident)}/files", timeout=15)
        except Exception:
            continue
        files = meta.get("result") or []
        best_file = None
        for fobj in files:
            name = str(fobj.get("name") or "")
            if not name.lower().endswith(".mp4"):
                continue
            try:
                sz = int(fobj.get("size") or 0)
            except ValueError:
                sz = 0
            # 选择 800KB ~ 42MB 的轻量高清预览或短片，保证拉取速度
            if 800_000 <= sz <= 42 * 1024 * 1024:
                best_file = name
                break
        if not best_file:
            continue
        dl_url = f"https://archive.org/download/{urllib.parse.quote(ident)}/{urllib.parse.quote(best_file)}"
        raw_file = _download(
            dl_url,
            cache_raw,
            f"archive_raw_{len(entries) + 1}_{_slug(ident)[:20]}",
            default_ext=".mp4",
            timeout=_TIMEOUT_VIDEO,
            max_bytes=_MAX_VIDEO_BYTES,
        )
        if not raw_file:
            continue
        mp4_out = out_dir / f"archive_vid_{len(entries) + 1}_{_slug(ident)[:20]}.mp4"
        converted = _transcode_video_to_standard_mp4(raw_file, mp4_out, max_sec=18.0)
        if not converted:
            continue
        try:
            vinfo = probe_video(converted)
            vw, vh, vdur = int(vinfo["width"]), int(vinfo["height"]), round(float(vinfo["duration"]), 2)
        except Exception:
            continue
        accepted, framed_only = classify_stock_resolution(
            vw, vh, orientation=orientation, is_portrait=is_portrait, is_video=True
        )
        if not accepted or vdur < 1.5:
            converted.unlink(missing_ok=True)
            continue
        lic = str(doc.get("licenseurl") or "Internet Archive Public/CC")
        entries.append({
            "file": str(converted),
            "raw_file": str(raw_file),
            "provider": "archive",
            "license": lic,
            "creator": str(doc.get("creator") or "Internet Archive")[:80],
            "title": str(doc.get("title") or ident)[:100],
            "source": f"https://archive.org/details/{ident}",
            "width": vw,
            "height": vh,
            "framed_only": framed_only,
            "duration_sec": vdur,
            "attribution_required": "publicdomain" not in lic.lower() and "/zero/" not in lic.lower(),
        })
    return entries


def _sha256_path(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def promote_to_local_library(
    file_path: str | Path,
    tags: list[str] | None = None,
    description: str = "",
    license_name: str = "free-stock",
    creator: str = "",
    source: str = "",
    origin_project: str = "",
) -> dict[str, Any] | None:
    """将验证合格的外部视频/图片按 SHA-256 去重自动沉淀进全局共享池 assets/broll_library/。"""
    src = Path(file_path).resolve()
    if not src.is_file():
        return None
    ext = src.suffix.lower()
    if ext in _VIDEO_EXTS:
        sub_folder = "videos"
        try:
            vinfo = probe_video(src)
            vw_p, vh_p = int(vinfo.get("width", 0)), int(vinfo.get("height", 0))
            if vh_p >= vw_p and vh_p > 0:
                if min(vw_p, vh_p) < 720 or float(vinfo.get("duration", 0)) < 1.2:
                    return None
            elif vw_p < _FRAMED_MIN_WIDTH or float(vinfo.get("duration", 0)) < 1.2:
                return None
        except Exception:
            return None
    elif ext in _IMAGE_EXTS:
        sub_folder = "images"
        try:
            with Image.open(src) as im:
                w, h = im.size
            if w < _FRAMED_MIN_WIDTH or h < 450:
                return None
        except Exception:
            return None
    else:
        return None

    ASSETS_BROLL_LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
    idx_file = ASSETS_BROLL_LIBRARY_DIR / "index.json"
    idx_data: dict[str, Any] = {"version": 2, "assets": []}
    if idx_file.is_file():
        try:
            loaded = json.loads(idx_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("assets"), list):
                idx_data = loaded
            elif isinstance(loaded, list):
                idx_data = {"version": 2, "assets": loaded}
        except Exception:
            pass

    digest = _sha256_path(src)
    clean_tags = [str(t).strip() for t in (tags or []) if str(t).strip()]
    for existing in idx_data["assets"]:
        if existing.get("sha256") == digest:
            merged_tags = list(dict.fromkeys([*(existing.get("tags") or []), *clean_tags]))
            existing["tags"] = merged_tags
            if origin_project and not str(existing.get("origin_project") or "").strip():
                existing["origin_project"] = origin_project
            idx_file.write_text(json.dumps(idx_data, ensure_ascii=False, indent=2), encoding="utf-8")
            return existing

    target_dir = ASSETS_BROLL_LIBRARY_DIR / sub_folder
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{_slug(src.stem)[:42]}_{digest[:8]}{ext}"
    dst = target_dir / safe_name
    if not dst.is_file():
        shutil.copy2(src, dst)

    rel_posix = dst.relative_to(ASSETS_BROLL_LIBRARY_DIR).as_posix()
    rec = {
        "file": rel_posix,
        "sha256": digest,
        "kind": "video" if sub_folder == "videos" else "image",
        "tags": clean_tags,
        "description": description,
        "license": license_name,
        "creator": creator,
        "source": source,
    }
    if origin_project:
        rec["origin_project"] = origin_project
    idx_data["assets"].append(rec)
    idx_file.write_text(json.dumps(idx_data, ensure_ascii=False, indent=2), encoding="utf-8")
    return rec


def seed_local_library_from_workspace() -> dict[str, int]:
    """将仓库现有 projects/*/assets/broll/ 中的高分实拍视频与图片种子入库至共享素材池。"""
    projects_root = ROOT_DIR / "projects"
    added_vid = 0
    added_img = 0
    if not projects_root.is_dir():
        return {"videos": 0, "images": 0}

    for proj in sorted(projects_root.iterdir()):
        if not proj.is_dir():
            continue
        ledger_map: dict[str, dict[str, Any]] = {}
        lf = proj / "footage-ledger.json"
        if lf.is_file():
            try:
                ld = json.loads(lf.read_text(encoding="utf-8"))
                for a in ld.get("assets") or []:
                    if a.get("path"):
                        ledger_map[str(Path(a["path"]).resolve())] = a
            except Exception:
                pass
        broll_dir = proj / "assets" / "broll"
        if not broll_dir.is_dir():
            continue
        for media_file in sorted(broll_dir.rglob("*")):
            if not media_file.is_file():
                continue
            ext = media_file.suffix.lower()
            if ext not in (_VIDEO_EXTS | _IMAGE_EXTS):
                continue
            meta = ledger_map.get(str(media_file.resolve())) or {}
            note = str(meta.get("review_note") or media_file.stem.replace("_", " "))
            stem_words = [w for w in re.split(r"[_\-\s]+", media_file.stem) if w and w not in ("vid", "img", "broll")]
            rec = promote_to_local_library(
                media_file,
                tags=[*stem_words, *re.findall(r"[\u4e00-\u9fff]{2,6}|[a-zA-Z]{3,}", note)[:8]],
                description=note,
                license_name=str(meta.get("license") or "workspace-seed"),
                creator=str(meta.get("provider") or proj.name),
            )
            if rec:
                if rec.get("kind") == "video":
                    added_vid += 1
                else:
                    added_img += 1
    return {"videos": added_vid, "images": added_img}


_FETCHERS = {
    "local": _fetch_local_library,
    "openverse": _fetch_openverse,
    "wikimedia": _fetch_wikimedia,
    "nasa": _fetch_nasa,
    "archive": _fetch_archive,
    "pexels": _fetch_pexels,
    "pixabay": _fetch_pixabay,
    "kenney": _fetch_kenney_sfx,
    "freesound": _fetch_freesound,
    "mixkit": _fetch_mixkit_sfx,
}


def available_providers(
    kind: str = "image",
    forced: str | None = None,
    include_local: bool = True,
    prefer_fresh: bool = True,
) -> list[str]:
    from .sfx import resolve_source_priority

    sfx_priority = [p for p in resolve_source_priority() if p in ("kenney", "freesound", "mixkit")]
    if prefer_fresh and kind in ("image", "video"):
        # 主力高速外网源(pexels/pixabay)最优先 -> 其次本地未冷却新鲜素材(local_fresh) -> 慢速免Key外网 -> 本地冷却兜底(local)
        local_fresh = ["local_fresh"] if include_local else []
        local_fallback = ["local"] if include_local else []
        order = {
            "image": ["pexels", "pixabay"] + local_fresh + ["openverse", "wikimedia", "nasa"] + local_fallback,
            "video": ["pexels", "pixabay"] + local_fresh + ["mixkit", "wikimedia", "nasa", "archive"] + local_fallback,
        }.get(kind, [])
    else:
        order = {
            "image": (["local"] if include_local else []) + ["pexels", "pixabay", "openverse", "wikimedia", "nasa"],
            "video": (["local"] if include_local else []) + ["pexels", "pixabay", "mixkit", "wikimedia", "nasa", "archive"],
            "sfx": (["local"] if include_local else []) + (sfx_priority or ["kenney", "freesound", "mixkit"]),
        }.get(kind, [])
    if forced:
        forced_low = forced.lower()
        all_valid = set(order) | {"local"}
        order = [forced_low] if forced_low in all_valid else []
    free_providers = {"openverse", "wikimedia", "nasa", "archive", "kenney", "freesound", "mixkit"}
    result: list[str] = []
    has_local = bool(list_local_library_assets(kind=kind)) if include_local or (forced and forced.lower() == "local") else False
    for p in order:
        if p in ("local", "local_fresh"):
            if has_local:
                result.append(p)
        elif p in free_providers or bool(get_secret(f"{p.upper()}_API_KEY")):
            result.append(p)
    return result


def fetch_stock_assets(
    project_dir: str | Path,
    query: str,
    kind: str = "image",
    count: int = 4,
    provider: str | None = None,
    min_width: int = _MIN_WIDTH,
    max_external_failures: int = 3,
    aggregate: bool = False,
    extra_queries: list[str] | None = None,
    auto_promote: bool = False,
    tags: list[str] | None = None,
    prefer_fresh: bool = True,
    broll_ledger_path: str | Path | None = None,
    cooldown_projects: int = DEFAULT_BROLL_COOLDOWN_PROJECTS,
    allow_recent: bool = False,
    origin_project: str = "",
    orientation: str = "landscape",
    is_portrait: bool = False,
) -> dict[str, Any]:
    """拉取指定主题的 B-roll 候选素材并写入 manifest.json（默认外部拉新优先，本地池跨片冷却兜底）。"""
    if kind not in ("image", "video", "sfx"):
        raise ValueError(f"不支持的素材类型 {kind!r}，可选: image / video / sfx")
    portrait_mode = _is_portrait_orientation(orientation, is_portrait)
    orient_norm = "portrait" if portrait_mode else "landscape"
    providers = available_providers(kind=kind, forced=provider, prefer_fresh=prefer_fresh)
    if not providers:
        raise RuntimeError(
            f"当前无可用 {kind} 素材源；可配置 .env 中的 PEXELS_API_KEY / PIXABAY_API_KEY，"
            "或向 assets/broll_library/ 放入本地空镜素材。"
        )

    proj = Path(project_dir).resolve()
    slug_main = _slug(query)
    out_dir = proj / "assets" / "stock" / slug_main
    raw_dir = proj / "assets" / "raw" / slug_main
    out_dir.mkdir(parents=True, exist_ok=True)

    target_total = max(1, min(int(count), 24))
    query_variants = list(dict.fromkeys([q.strip() for q in [query, *(extra_queries or [])] if q and q.strip()]))

    entries: list[dict[str, Any]] = []
    seen_sha: set[str] = set()
    used_providers: list[str] = []
    errors: list[str] = []
    ext_failures = 0

    for q_idx, q_str in enumerate(query_variants):
        if len(entries) >= target_total:
            break
        q_sub_dir = out_dir if q_idx == 0 else (out_dir / f"alt_{q_idx}_{_slug(q_str)[:24]}")
        q_sub_dir.mkdir(parents=True, exist_ok=True)

        for name in providers:
            need = target_total - len(entries)
            if need <= 0:
                break
            is_local_stage = name in ("local", "local_fresh")
            pub_name = "local" if is_local_stage else name
            # 外部熔断：外网连续失败达到上限后跳过其余外网源，但不跳过排在后面的 local 冷却兜底
            if (not is_local_stage) and ext_failures >= max_external_failures and not entries:
                continue
            # 本地库仅支持中英标签匹配，外部英文免 Key 源优先用英文变体词提高命中率
            if name in ("openverse", "wikimedia", "nasa", "archive") and re.search(r"[\u4e00-\u9fff]", q_str) and len(query_variants) > 1:
                english_alts = [v for v in query_variants if not re.search(r"[\u4e00-\u9fff]", v)]
                if english_alts and q_str not in english_alts:
                    continue
            prov_dir = q_sub_dir if not aggregate else (q_sub_dir / pub_name)
            prov_dir.mkdir(parents=True, exist_ok=True)
            try:
                if is_local_stage:
                    batch = _fetch_local_library(
                        q_str,
                        kind,
                        max(1, min(need, 12)),
                        prov_dir,
                        "",
                        min_width,
                        raw_dir,
                        exclude_project=proj.name,
                        ledger_path=broll_ledger_path,
                        fresh_only=(name == "local_fresh"),
                        cooldown_projects=0 if allow_recent else max(0, int(cooldown_projects)),
                        min_eff_score=None if allow_recent else 0.05,
                        orientation=orient_norm,
                        is_portrait=portrait_mode,
                    )
                else:
                    batch = _FETCHERS[name](
                        q_str,
                        kind,
                        max(1, min(need, 12)),
                        prov_dir,
                        get_secret(f"{name.upper()}_API_KEY") if name not in ("local", "openverse", "wikimedia", "nasa", "archive") else "",
                        min_width,
                        raw_dir,
                        orientation=orient_norm,
                        is_portrait=portrait_mode,
                    )
            except Exception as exc:
                errors.append(f"{pub_name}({q_str}): {exc}")
                if not is_local_stage:
                    ext_failures += 1
                continue

            if batch:
                added_here = 0
                for item in batch:
                    fp = Path(item["file"])
                    if not fp.is_file():
                        continue
                    digest = _sha256_path(fp)
                    if digest in seen_sha:
                        continue
                    seen_sha.add(digest)
                    item["sha256"] = digest
                    item["matched_query"] = q_str
                    entries.append(item)
                    added_here += 1
                    if auto_promote and (not is_local_stage) and kind in ("image", "video"):
                        promote_to_local_library(
                            fp,
                            tags=list(dict.fromkeys([query, q_str, *(tags or [])])),
                            description=str(item.get("title") or query),
                            license_name=str(item.get("license") or name),
                            creator=str(item.get("creator") or name),
                            source=str(item.get("source") or ""),
                            origin_project=origin_project,
                        )
                    if len(entries) >= target_total:
                        break
                if added_here > 0 and pub_name not in used_providers:
                    used_providers.append(pub_name)
                if not aggregate and entries:
                    break
            else:
                if not is_local_stage:
                    ext_failures += 1
        if not aggregate and entries:
            break

    if not entries:
        raise RuntimeError(
            f"未找到 {query!r} ({kind}) 候选素材，已尝试 {providers}，错误: {'; '.join(errors) or '无命中'}"
        )

    primary_prov = "+".join(used_providers) if len(used_providers) > 1 else entries[0]["provider"]
    manifest_path = out_dir / "manifest.json"
    payload = {
        "query": query,
        "query_variants": query_variants,
        "kind": kind,
        "provider": primary_prov,
        "providers_used": used_providers,
        "orientation": orient_norm,
        "candidates": entries,
    }
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "dir": str(out_dir),
        "manifest": str(manifest_path),
        "provider": primary_prov,
        "providers_used": used_providers,
        "count": len(entries),
        "candidates": entries,
    }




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
