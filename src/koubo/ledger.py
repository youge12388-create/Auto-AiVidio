"""素材审片评分与防复用台账（footage-ledger.json）模块。

核心职责：
- 计算项目引用及候选素材的 SHA-256 哈希，杜绝改名或跨目录拷贝导致的重复复用；
- 汇总每份素材的来源、版权、分辨率、时长、1-5 分视觉审片评分与在本片中的使用时间区间；
- 严禁同一图片素材在单条视频内重复使用；对长视频源允许裁切不同非重叠高光区间，但硬性拦截区间重叠复用。
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from PIL import Image

from .compose import _estimate_storyboard_duration_from_dict, _load_project_inputs
from .config import TOP_BAR_HEIGHT, resolve_canvas_size
from .face import load_project_face
from .media import is_image_path, is_video_path, normalize_media_clips, resolve_media_path
from .probe import probe_video

_MEDIA_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".mp4", ".mov", ".mkv", ".webm"}


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_manifests_metadata(proj: Path) -> dict[str, dict[str, Any]]:
    """收集 stock 与 receipts 的 manifest.json 元数据，按解析后绝对路径小写索引。"""
    meta_map: dict[str, dict[str, Any]] = {}
    for folder in (proj / "assets" / "stock", proj / "assets" / "receipts"):
        if not folder.exists():
            continue
        for mf in folder.rglob("manifest.json"):
            try:
                data = json.loads(mf.read_text(encoding="utf-8"))
            except Exception:
                continue
            items = []
            if isinstance(data, dict):
                items.extend(data.get("candidates") or [])
                items.extend(data.get("receipts") or [])
            for it in items:
                fp = it.get("file")
                if not fp:
                    continue
                p = Path(fp)
                if not p.is_absolute():
                    p = (mf.parent / p).resolve()
                else:
                    p = p.resolve()
                meta_map[str(p).lower()] = it
    return meta_map


def _load_existing_reviews(ledger_path: Path) -> dict[str, dict[str, Any]]:
    """保留已有 footage-ledger.json 中已记录的人工/AI 视觉审片评分与备注。"""
    if not ledger_path.is_file():
        return {}
    try:
        data = json.loads(ledger_path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    reviews: dict[str, dict[str, Any]] = {}
    for item in data.get("assets") or []:
        sha = str(item.get("sha256", "")).strip()
        if sha and (item.get("review_score") is not None or item.get("review_note")):
            reviews[sha] = {
                "review_score": item.get("review_score"),
                "review_note": item.get("review_note", ""),
            }
    return reviews


def _load_storyboard_reviews(proj: Path, storyboard: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """读取 storyboard.meta.visual_reviews 审片打分（兼容 dict 与 list 两种写法），返回 (路径索引, 文件名兜底索引)。"""
    raw = (storyboard.get("meta") or {}).get("visual_reviews")
    pairs: list[tuple[str, Any]] = []
    if isinstance(raw, dict):
        pairs = list(raw.items())
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict) and (item.get("asset") or item.get("file") or item.get("path")):
                k = str(item.get("asset") or item.get("file") or item.get("path"))
                pairs.append((k, item))
    if not pairs:
        return {}, {}
    by_path: dict[str, dict[str, Any]] = {}
    by_name: dict[str, dict[str, Any]] = {}
    for raw_key, val in pairs:
        if isinstance(val, dict):
            score = val.get("score") if val.get("score") is not None else val.get("review_score")
            note = str(val.get("note") or val.get("notes") or val.get("review_note") or "").strip()
        elif isinstance(val, (int, float)):
            score = float(val)
            note = ""
        else:
            continue
        if score is None and not note:
            continue
        entry = {
            "review_score": float(score) if score is not None else None,
            "review_note": note,
        }
        key_str = str(raw_key).strip()
        if not key_str:
            continue
        norm_rel = key_str.replace("\\", "/").lstrip("./").lower()
        by_path[norm_rel] = entry
        resolved = resolve_media_path(proj, key_str)
        by_path[str(resolved.resolve()).lower()] = entry
        by_name[Path(key_str).name.lower()] = entry
    return by_path, by_name


def _collect_scene_embedded_media(proj: Path, storyboard: dict[str, Any]) -> list[dict[str, Any]]:
    """提取 scenes[*].data 中内嵌引用的图片/视频路径及其时间段。"""
    usages: list[dict[str, Any]] = []
    for idx, sc in enumerate(storyboard.get("scenes") or []):
        st = float(sc.get("start", 0.0))
        ed = float(sc.get("end", st))
        tpl = str(sc.get("template", "scene"))

        _skip_keys = {"source_note", "caption", "note", "title", "quote", "label", "text", "eyebrow", "subline"}

        def walk(obj: Any, key_path: str) -> None:
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if str(k).lower() in _skip_keys:
                        continue
                    walk(v, f"{key_path}.{k}" if key_path else str(k))
            elif isinstance(obj, list):
                for i, v in enumerate(obj):
                    walk(v, f"{key_path}[{i}]")
            elif isinstance(obj, str):
                low = obj.lower().strip()
                if any(low.endswith(ext) for ext in _MEDIA_EXTS) and not low.startswith(("http://", "https://")):
                    p = resolve_media_path(proj, obj)
                    usages.append({
                        "source_kind": "scene_embed",
                        "ref_id": f"scene_{idx:02d}:{tpl}:{key_path}",
                        "src_raw": obj,
                        "path": p,
                        "media_type": "video" if is_video_path(p) else "photo",
                        "actual_kind": "video" if is_video_path(p) else ("photo" if is_image_path(p) else "unknown"),
                        "layout": "scene_embed",
                        "start": round(st, 3),
                        "end": round(ed, 3),
                        "trim_start": 0.0,
                        "trim_end": round(max(0.0, ed - st), 3),
                        "score": sc.get("broll_score"),
                    })

        walk(sc.get("data") or {}, "")
    return usages


def _probe_asset_specs(path: Path) -> tuple[int, int, float]:
    if not path.is_file():
        return 0, 0, 0.0
    if is_video_path(path):
        try:
            info = probe_video(path)
            return int(info["width"]), int(info["height"]), round(float(info["duration"]), 2)
        except Exception:
            return 0, 0, 0.0
    if is_image_path(path):
        try:
            with Image.open(path) as im:
                return int(im.size[0]), int(im.size[1]), 0.0
        except Exception:
            return 0, 0, 0.0
    return 0, 0, 0.0


def build_footage_ledger(
    project_dir: str | Path,
    write: bool = True,
) -> dict[str, Any]:
    """扫描项目分镜引用与磁盘候选素材，生成/更新 footage-ledger.json 并检测复用违规。"""
    proj = Path(project_dir).resolve()
    storyboard, _, cut_path = _load_project_inputs(proj, allow_missing_cut_if_no_presenter=True)
    duration = (
        float(probe_video(cut_path)["duration"])
        if (cut_path is not None and cut_path.is_file())
        else _estimate_storyboard_duration_from_dict(storyboard)
    )
    meta = storyboard.get("meta") or {}
    cw, ch, _ = resolve_canvas_size(meta)
    topbar_h = int(meta.get("topbar_height", TOP_BAR_HEIGHT))
    face = load_project_face(proj, storyboard)

    ledger_path = proj / "footage-ledger.json"
    existing_reviews = _load_existing_reviews(ledger_path)
    sb_reviews_by_path, sb_reviews_by_name = _load_storyboard_reviews(proj, storyboard)
    manifests_meta = _load_manifests_metadata(proj)

    # 1. 收集全部实际使用记录（media_clips + scene 内嵌图片）
    norm_clips = normalize_media_clips(
        proj,
        storyboard,
        duration=duration,
        canvas_w=cw,
        canvas_h=ch,
        topbar_h=topbar_h,
        face=face,
    )
    usages: list[dict[str, Any]] = []
    for c in norm_clips:
        trim_st = float(c["trim_start"])
        trim_ed = trim_st + float(c["duration"])
        usages.append({
            "source_kind": "media_clip",
            "ref_id": c["id"],
            "src_raw": c["src_raw"],
            "path": c["src_path"],
            "media_type": c["media_type"],
            "actual_kind": c["actual_kind"],
            "layout": c["layout"],
            "start": round(float(c["start"]), 3),
            "end": round(float(c["end"]), 3),
            "trim_start": round(trim_st, 3),
            "trim_end": round(trim_ed, 3),
            "score": c.get("score"),
            "note": str(c.get("note", "")),
        })

    usages.extend(_collect_scene_embedded_media(proj, storyboard))

    # 2. 按 SHA-256 聚合所有已引用与磁盘候选素材
    sha_to_asset: dict[str, dict[str, Any]] = {}
    sha_to_usages: dict[str, list[dict[str, Any]]] = defaultdict(list)
    missing_files: list[str] = []

    def register_file(path: Path, media_type_hint: str = "") -> str | None:
        if not path.is_file():
            return None
        sha = compute_sha256(path)
        if sha not in sha_to_asset:
            w, h, dur = _probe_asset_specs(path)
            resolved_low = str(path.resolve()).lower()
            m_meta = manifests_meta.get(resolved_low) or {}
            prev_rev = existing_reviews.get(sha) or {}
            try:
                rel = path.resolve().relative_to(proj).as_posix()
            except ValueError:
                rel = str(path.resolve())
            sb_rev = (
                sb_reviews_by_path.get(resolved_low)
                or sb_reviews_by_path.get(rel.lower())
                or sb_reviews_by_name.get(path.name.lower())
                or {}
            )
            rev_score = sb_rev.get("review_score") if sb_rev.get("review_score") is not None else prev_rev.get("review_score")
            rev_note = sb_rev.get("review_note") or prev_rev.get("review_note", "")
            sha_to_asset[sha] = {
                "sha256": sha,
                "path": str(path.resolve()),
                "rel_path": rel,
                "actual_kind": "video" if is_video_path(path) else ("photo" if is_image_path(path) else "unknown"),
                "media_type": media_type_hint or m_meta.get("media_type") or ("video" if is_video_path(path) else "photo"),
                "provider": str(m_meta.get("provider", "own_asset" if rel.startswith("assets/own/") else "project_local")),
                "license": str(m_meta.get("license", "user_owned" if rel.startswith("assets/own/") else "unspecified")),
                "source": str(m_meta.get("source") or m_meta.get("url") or ""),
                "width": w,
                "height": h,
                "duration_sec": dur,
                "review_score": rev_score,
                "review_note": rev_note,
                "usages": [],
            }
        return sha

    for u in usages:
        p: Path = u["path"]
        if not p.is_file():
            missing_files.append(f"{u['ref_id']} -> {u['src_raw']}")
            continue
        sha = register_file(p, media_type_hint=u["media_type"])
        if sha is None:
            continue
        usage_entry = {
            "source_kind": u["source_kind"],
            "ref_id": u["ref_id"],
            "layout": u["layout"],
            "media_type": u["media_type"],
            "start": u["start"],
            "end": u["end"],
            "trim_start": u["trim_start"],
            "trim_end": u["trim_end"],
        }
        sha_to_asset[sha]["usages"].append(usage_entry)
        sha_to_usages[sha].append(usage_entry)
        if u.get("score") is not None:
            sha_to_asset[sha]["review_score"] = float(u["score"])
        if u.get("note") and not sha_to_asset[sha]["review_note"]:
            sha_to_asset[sha]["review_note"] = str(u["note"])

    # 也登记项目磁盘上的候选素材与自有素材（便于审片打分台账完整）
    for folder, hint in (
        (proj / "assets" / "own", ""),
        (proj / "assets" / "broll", "photo"),
        (proj / "assets" / "stock", ""),
        (proj / "assets" / "receipts", "receipt"),
    ):
        if not folder.exists():
            continue
        for p in sorted(folder.rglob("*")):
            if p.is_file() and p.suffix.lower() in _MEDIA_EXTS:
                register_file(p, media_type_hint=hint)

    # 3. 防复用违规检测
    reuse_violations: list[dict[str, Any]] = []
    for sha, u_list in sha_to_usages.items():
        if len(u_list) <= 1:
            continue
        asset = sha_to_asset[sha]
        if asset["actual_kind"] == "video":
            # 视频允许从同一长源裁切完全不重叠的不同区间；若区间重叠超过 0.25s 则判定复用违规
            sorted_u = sorted(u_list, key=lambda x: (x["trim_start"], x["start"]))
            overlaps: list[str] = []
            for i in range(len(sorted_u)):
                for j in range(i + 1, len(sorted_u)):
                    a, b = sorted_u[i], sorted_u[j]
                    ov = min(a["trim_end"], b["trim_end"]) - max(a["trim_start"], b["trim_start"])
                    if ov > 0.25:
                        overlaps.append(
                            f"{a['ref_id']}[{a['trim_start']:.1f}-{a['trim_end']:.1f}s] 与 "
                            f"{b['ref_id']}[{b['trim_start']:.1f}-{b['trim_end']:.1f}s] 重叠 {ov:.1f}s"
                        )
            if overlaps:
                reuse_violations.append({
                    "sha256": sha[:12],
                    "file": asset["rel_path"],
                    "kind": "video_segment_overlap",
                    "count": len(u_list),
                    "detail": "; ".join(overlaps),
                })
        else:
            refs = [f"{u['ref_id']}({u['start']:.1f}-{u['end']:.1f}s)" for u in u_list]
            reuse_violations.append({
                "sha256": sha[:12],
                "file": asset["rel_path"],
                "kind": "image_duplicate_reuse",
                "count": len(u_list),
                "detail": f"同一图片素材被重复使用 {len(u_list)} 次: {', '.join(refs)}",
            })

    assets_list = sorted(sha_to_asset.values(), key=lambda x: (len(x["usages"]) == 0, x["rel_path"]))
    used_assets = [a for a in assets_list if a["usages"]]
    reviewed_used = [a for a in used_assets if a.get("review_score") is not None]

    ledger = {
        "project": proj.name,
        "summary": {
            "total_assets_indexed": len(assets_list),
            "used_unique_assets": len(used_assets),
            "used_video_assets": sum(1 for a in used_assets if a["actual_kind"] == "video"),
            "used_photo_assets": sum(1 for a in used_assets if a["actual_kind"] == "photo"),
            "total_usages": sum(len(a["usages"]) for a in used_assets),
            "reviewed_used_count": len(reviewed_used),
            "missing_count": len(missing_files),
            "reuse_violation_count": len(reuse_violations),
        },
        "missing_files": missing_files,
        "reuse_violations": reuse_violations,
        "assets": assets_list,
    }

    if write:
        ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
    ledger["ledger_path"] = str(ledger_path)
    return ledger
