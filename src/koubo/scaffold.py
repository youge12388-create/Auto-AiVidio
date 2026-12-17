"""纯时间轴与高清素材结构骨架生成器（无模板 / 无固定配色 / 100% 自由画布）。

职责边界：
- 仅做机械性的时间轴切分、自有/实拍高清素材防复用挂载、人像出镜节奏占位与 BGM 基底配置；
- **绝不注入任何固定主题色、固定背景色、顶栏或旧内置模板名**；
- 在项目目录同步生成空白自由画布入口 `scenes.js` 与 `scenes.css`（若尚不存在），
  把每一幕的审美、色彩、光影材质、构图与动效 100% 交由 AI 按文案与素材自由创作。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from PIL import Image

from .config import resolve_canvas_size
from .matcher import analyze_content_slots
from .media import IMAGE_EXTS, VIDEO_EXTS
from .probe import probe_video


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _discover_project_media(proj: Path) -> list[dict[str, Any]]:
    """按自有素材优先顺序扫描项目已有视频/图片/网页证据，并探测真实宽高。"""
    assets_root = proj / "assets"
    if not assets_root.is_dir():
        return []

    buckets = [
        ("own", assets_root / "own", 1),
        ("broll", assets_root / "broll", 2),
        ("stock", assets_root / "stock", 3),
        ("receipts", assets_root / "receipts", 4),
    ]
    found: list[dict[str, Any]] = []
    seen_sha: set[str] = set()

    for source_tag, folder, prio in buckets:
        if not folder.is_dir():
            continue
        for fp in sorted(folder.rglob("*")):
            if not fp.is_file() or fp.name.startswith("."):
                continue
            ext = fp.suffix.lower()
            if ext not in VIDEO_EXTS and ext not in IMAGE_EXTS:
                continue
            sha = _sha256(fp)
            if sha in seen_sha:
                continue
            seen_sha.add(sha)
            rel = fp.relative_to(proj).as_posix()
            is_vid = ext in VIDEO_EXTS
            dur = 0.0
            w, h = 0, 0
            if is_vid:
                try:
                    info = probe_video(fp)
                    dur = float(info.get("duration") or 0.0)
                    w = int(info.get("width") or 0)
                    h = int(info.get("height") or 0)
                except Exception:
                    pass
            else:
                try:
                    with Image.open(fp) as im:
                        w, h = im.size
                except Exception:
                    pass
            found.append({
                "src": rel,
                "source": source_tag,
                "prio": prio,
                "kind": "video" if is_vid else ("receipt" if source_tag == "receipts" else "image"),
                "width": w,
                "height": h,
                "duration": round(dur, 2),
                "sha256": sha,
            })

    found.sort(key=lambda x: (x["prio"], 0 if x["kind"] == "video" else 1, x["src"]))
    return found


def _normalize_plan_asset(
    proj: Path,
    raw_path: Any,
    *,
    kind_hint: str = "",
    source_hint: str = "",
) -> dict[str, Any] | None:
    raw = str(raw_path or "").strip()
    if not raw:
        return None
    p = Path(raw)
    if p.is_absolute():
        try:
            rel = p.resolve().relative_to(proj.resolve()).as_posix()
        except ValueError:
            rel = p.resolve().as_posix()
    else:
        rel = raw.replace("\\", "/")
    ext = Path(rel).suffix.lower()
    if ext in VIDEO_EXTS:
        kind = "video"
    elif ext in IMAGE_EXTS:
        kind = "image"
    else:
        kind = kind_hint or "image"
    if kind_hint == "receipt" and kind != "video":
        kind = "receipt"
    low = "/" + rel.lower().lstrip("/")
    source = source_hint
    if not source:
        if "/assets/own/" in low:
            source = "own"
        elif "/assets/stock/" in low:
            source = "stock"
        elif "/assets/receipts/" in low:
            source = "receipts"
        elif "/assets/broll/" in low or "/assets/broll_library/" in low:
            source = "broll"
        else:
            source = "stock"
    return {"src": rel, "source": source, "kind": kind}


def _plan_slot_candidates(proj: Path, plan_slot: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not isinstance(plan_slot, dict):
        return []
    mc = plan_slot.get("matched_candidates") if isinstance(plan_slot.get("matched_candidates"), dict) else {}
    prefer = str(((plan_slot.get("recommended_broll") or {}).get("prefer_kind") or "")).strip().lower()
    own_hits = mc.get("own_hits") or []
    videos = mc.get("videos") or []
    images = mc.get("images") or []
    receipt = mc.get("receipt")
    groups: list[tuple[Any, str, str]] = [(own_hits, "", "own")]
    if prefer == "receipt":
        groups.extend([([receipt], "receipt", ""), (videos, "video", ""), (images, "image", "")])
    elif prefer == "image":
        groups.extend([(images, "image", ""), (videos, "video", ""), ([receipt], "receipt", "")])
    else:
        groups.extend([(videos, "video", ""), (images, "image", ""), ([receipt], "receipt", "")])
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for items, kind_hint, source_hint in groups:
        if isinstance(items, str):
            items = [items]
        for it in items or []:
            if isinstance(it, dict):
                raw = it.get("file") or it.get("src") or it.get("path")
                kh = str(it.get("kind") or kind_hint or "")
                sh = str(it.get("source") or source_hint or "")
            else:
                raw, kh, sh = it, kind_hint, source_hint
            asset = _normalize_plan_asset(proj, raw, kind_hint=kh, source_hint=sh)
            if asset is None or asset["src"] in seen:
                continue
            seen.add(asset["src"])
            out.append(asset)
    return out


def _best_plan_slot_for_scene(plan_slots: list[dict[str, Any]], scene: dict[str, Any]) -> dict[str, Any] | None:
    if not plan_slots:
        return None
    st = float(scene.get("start", 0.0))
    ed = float(scene.get("end", st))
    best: dict[str, Any] | None = None
    best_score = 0.0
    for sl in plan_slots:
        if not isinstance(sl, dict):
            continue
        sst = float(sl.get("start", 0.0))
        sed = float(sl.get("end", sst))
        overlap = max(0.0, min(ed, sed) - max(st, sst))
        if overlap > 0:
            score = overlap / max(0.1, min(ed - st, sed - sst))
        else:
            score = -abs((st + ed) * 0.5 - (sst + sed) * 0.5) / 100.0
        if score > best_score:
            best_score = score
            best = sl
    return best


def _build_starter_scenes_js(scenes: list[dict[str, Any]]) -> str:
    """生成零预设样式的自由画布起始脚本，供 AI 逐幕挥洒创作。"""
    lines = [
        "/**",
        " * 项目专属自由画布场景脚本（零固定模板、零固定背景色）",
        " * 可自由使用原生 HTML/CSS、精细 SVG、Canvas 2D、WebGL/Three.js 与 Lottie。",
        " * 所有动效必须是 ctx.localT / ctx.t 的纯函数，严禁使用 setTimeout 或 Date.now。",
        " */",
        "(function () {",
        '  "use strict";',
        "  const KC = window.KouboCanvas;",
        "  if (!KC) return;",
        "  const { clamp, easeOutCubic, spring, stagger } = KC.math;",
        "",
        "  // 可选：如需贯穿全片的自由动态背景，可取消注释并编写：",
        "  // KC.defineBackdrop((ctx) => { ... });",
        "",
    ]
    for sc in scenes:
        rid = str(sc.get("renderer") or sc.get("id") or "s01")
        said = str(sc.get("said") or "").replace("*/", "").replace("\n", " ")[:48]
        lines.extend([
            f"  // [{sc['start']:.2f}s - {sc['end']:.2f}s] {said}",
            f'  KC.defineScene("{rid}", function (ctx) {{',
            "    const p = easeOutCubic(clamp(ctx.localT / 0.45, 0, 1));",
            '    return KC.el("div", {',
            '      className: "scene-shell",',
            "      style: {",
            '        position: "absolute", inset: "0", display: "flex",',
            '        alignItems: "center", justifyContent: "center",',
            "        opacity: p.toFixed(3),",
            "      },",
            '    }, KC.el("div", { className: "scene-placeholder", style: { fontSize: "56px", fontWeight: "700", color: "#fff" } }, ctx.data.headline || ""));',
            "  });",
            "",
        ])
    lines.append("})();")
    lines.append("")
    return "\n".join(lines)


def _build_starter_scenes_css() -> str:
    return (
        "/* 项目专属自由画布样式表：所有背景、光影、材质、配色与字体均由 AI 按本片文案与素材原创 */\n"
        ".scene-shell {\n"
        "  position: absolute;\n"
        "  inset: 0;\n"
        "  overflow: hidden;\n"
        "}\n"
    )


def assign_scene_media(proj: Path, scenes: list[dict], cw: int, ch: int, no_presenter: bool,
                       *, directed: bool = False) -> tuple[list[dict], dict]:
    """编译稿只采纳重叠时段的真实匹配。旧脚手架没有计划时仍可按目录选材。"""
    media_clips: list[dict[str, Any]] = []
    visual_reviews: dict[str, dict[str, Any]] = {}
    usable_slots = [sc for i, sc in enumerate(scenes) if (i > 0 or no_presenter)
                    and not (sc.get("no_edit") or sc.get("media_clip_id") or sc.get("component") or sc.get("html"))]
    match_plan_path = proj / "content_match_plan.json"
    match_plan_slots: list[dict[str, Any]] = []
    if match_plan_path.is_file():
        try:
            plan_data = json.loads(match_plan_path.read_text(encoding="utf-8"))
            if isinstance(plan_data, dict) and isinstance(plan_data.get("slots"), list):
                match_plan_slots = [x for x in plan_data["slots"] if isinstance(x, dict)]
        except Exception:
            match_plan_slots = []
    if directed and not match_plan_slots:
        return [], {}
    media_pool = _discover_project_media(proj)
    media_by_src = {m["src"]: m for m in media_pool}
    from .stock import get_recent_broll_usage, get_retired_broll_hashes
    blocked = set(get_recent_broll_usage(exclude_project=proj.name)) | set(get_retired_broll_hashes())
    fallback_cursor = 0
    for sc in usable_slots:
        asset = None
        slot = _best_plan_slot_for_scene(match_plan_slots, sc)
        for cand in _plan_slot_candidates(proj, slot):
            path = proj / cand["src"]
            if not path.is_file():
                continue
            digest = media_by_src.get(cand["src"], {}).get("sha256") or _sha256(path)
            if digest not in blocked:
                blocked.add(digest)
                asset = cand
                break
        if asset is None and not match_plan_slots:
            while fallback_cursor < len(media_pool):
                cand = media_pool[fallback_cursor]
                fallback_cursor += 1
                if cand["sha256"] not in blocked:
                    blocked.add(cand["sha256"])
                    asset = cand
                    break
        if asset is None:
            continue
        clip_id = f"clip_{len(media_clips) + 1:02d}"
        is_vid = asset["kind"] == "video"
        clip_entry: dict[str, Any] = {
            "id": clip_id,
            "src": asset["src"],
            "source": asset["source"],
            "media_type": asset["kind"],
            "start": sc["start"],
            "end": sc["end"],
            "layout": "auto",
            "frame": "auto",
        }
        if is_vid:
            # 只给同画幅视频申请满屏，清晰度和放大上限仍由媒体层判定。
            info = media_by_src.get(asset["src"], {})
            w, h = info.get("width"), info.get("height")
            if w and h and abs(w * ch / (h * cw) - 1) < 0.01:
                clip_entry.update(layout="full", fade_in=0, fade_out=0)
        else:
            clip_entry["ken_burns"] = False
        media_clips.append(clip_entry)
        sc["media_clip_id"] = clip_id
        if directed:
            sc["layer"] = "media_sandwich"
        visual_reviews[asset["src"]] = {
            "score": 0,
            "note": "待审片（请查看 output/assets_sheet.jpg 后填写真实 1-5 分评语）",
        }

    return media_clips, visual_reviews


def generate_scaffold(
    project_dir: str | Path,
    *,
    aspect: str = "16:9",
    pacing: str = "curated",
    editing_style: str | None = None,
    no_presenter: bool = False,
    brand: str = "",
    write: bool = True,
    overwrite_scenes_js: bool = False,
) -> dict[str, Any]:
    """生成纯时间轴 + 真实素材占位的无模板分镜底稿（storyboard.json + 空白 scenes.js/css）。"""
    proj = Path(project_dir).resolve()
    sb_path = proj / "storyboard.json"
    if sb_path.is_file():
        existing = json.loads(sb_path.read_text(encoding="utf-8"))
        if (existing.get("meta") or {}).get("visual_script"):
            # 编译稿已经确定时间、挂词和素材关系。只补画布入口，禁止再次按字幕分幕。
            return _write_scaffold(proj, existing, write, overwrite_scenes_js, compiled=True)
    sub_path = proj / "subtitles.json"
    cut_path = proj / "cut.mp4"
    ep_path = proj / "edit_plan.resolved.json"

    subtitles: list[dict[str, Any]] = []
    if sub_path.is_file():
        subtitles = json.loads(sub_path.read_text(encoding="utf-8"))

    duration = 0.0
    if cut_path.is_file():
        try:
            duration = float(probe_video(cut_path).get("duration") or 0.0)
        except Exception:
            duration = 0.0
    if duration <= 0.1 and subtitles:
        duration = max(float(s.get("end", 0.0)) for s in subtitles)
    duration = max(duration, 4.0)

    cw, ch, is_portrait = resolve_canvas_size({"aspect": aspect})

    # 1. 构建纯时间轴分幕（优先消费 edit_plan.resolved.json，否则按字幕语义切分）
    scenes: list[dict[str, Any]] = []
    no_edit_list: list[Any] = []
    if ep_path.is_file():
        ep = json.loads(ep_path.read_text(encoding="utf-8"))
        if not editing_style and ep.get("style"):
            editing_style = str(ep["style"])
        no_edit_list = ep.get("no_edit") if isinstance(ep.get("no_edit"), list) else []
        ev_list = [
            e for e in (ep.get("events") or [])
            if isinstance(e, dict) and str(e.get("layer") or "base") == "base"
        ]
        ev_list.sort(key=lambda x: float(x.get("t", 0.0)))
        for idx, ev in enumerate(ev_list, start=1):
            st = round(float(ev.get("t", 0.0)), 3)
            if ev.get("end") is not None:
                ed = round(float(ev["end"]), 3)
            elif idx < len(ev_list):
                ed = round(float(ev_list[idx].get("t", st + 3.0)), 3)
            else:
                ed = round(duration, 3)
            if ed <= st + 0.25:
                ed = round(st + 1.5, 3)
            rid = f"s{idx:02d}"
            scenes.append({
                "id": rid,
                "renderer": rid,
                "start": st,
                "end": min(round(duration, 3), ed),
                "said": str(ev.get("sentence_text") or "").strip(),
                "anchor_word": str(ev.get("at") or "").strip(),
                "why": str(ev.get("why") or "").strip(),
                "visual_brief": str(ev.get("show") or "待 AI 按文案与素材自由设计原创画面").strip(),
                "data": {},
                "_needs_polish": True,
            })
    else:
        slots = analyze_content_slots(subtitles, pacing=pacing, aspect="9:16" if is_portrait else "16:9", project_name=proj.name)
        for idx, sl in enumerate(slots, start=1):
            rid = f"s{idx:02d}"
            intent = sl.get("visual_intent") or {}
            scenes.append({
                "id": rid,
                "renderer": rid,
                "start": round(float(sl.get("start", 0.0)), 3),
                "end": round(float(sl.get("end", 0.0)), 3),
                "said": str(sl.get("text") or "").strip(),
                "visual_brief": str(intent.get("brief") or "待 AI 按文案与素材自由设计原创画面"),
                "sfx": str(intent.get("sfx") or ""),
                "data": {},
                "_needs_polish": True,
            })

    if not scenes:
        scenes = [{
            "id": "s01",
            "renderer": "s01",
            "start": 0.0,
            "end": round(duration, 3),
            "said": "",
            "visual_brief": "待 AI 按文案与素材自由设计原创画面",
            "data": {},
            "_needs_polish": True,
        }]

    media_clips, visual_reviews = assign_scene_media(proj, scenes, cw, ch, no_presenter)

    # 3. 构建自然呼吸的人像机位占位（纯配音模式全 hidden）
    if no_presenter or not cut_path.is_file():
        person_kfs = [{"t": 0.0, "mode": "hidden"}]
    else:
        person_kfs = [{"t": 0.0, "mode": "full", "dur": 0.4}]
        for idx, sc in enumerate(scenes):
            if idx == 0:
                continue
            if sc.get("media_clip_id"):
                person_kfs.append({"t": sc["start"], "mode": "hidden", "dur": 0.35})
            elif idx % 3 == 0:
                person_kfs.append({"t": sc["start"], "mode": "full", "dur": 0.4, "zoom": 1.06 if idx % 6 == 0 else 1.0})
            else:
                person_kfs.append({"t": sc["start"], "mode": "pip", "slot": "bottom-left", "dur": 0.45})

    storyboard: dict[str, Any] = {
        "meta": {
            "mode": "free_canvas",
            "aspect": "9:16" if is_portrait else "16:9",
            "width": cw,
            "height": ch,
            "fps": 30,
            "duration": round(duration, 3),
            "topbar_height": 0,
            "no_presenter": bool(no_presenter or not cut_path.is_file()),
            "brand": brand,
            "editing_style": editing_style or "",
            "art_direction": "待 AI 根据文案与素材原创定义（背景材质、色彩光影、字阶与动效语言）",
            "palette": {},
            "subtitle": {"style": "minimal_low"},
            "no_edit": no_edit_list,
            "visual_reviews": visual_reviews,
            "_needs_polish": True,
            "_polish_checklist": [
                "1. 在 scenes.js / scenes.css 或单幕独立 .html 中为每一幕自由原创画面（背景/光影/排版/SVG/Canvas/Three.js）",
                "2. 查看 output/assets_sheet.jpg 填写 meta.visual_reviews 真实 1-5 分评语并剔除弱相关素材",
                "3. 确定 meta.art_direction 与字幕自由配色（meta.subtitle），精修完所有场景后删除 _needs_polish 标记",
            ],
        },
        "chapters": [{"name": "开篇", "start": 0.0}],
        "person": person_kfs,
        "media_clips": media_clips,
        "scenes": scenes,
        "audio": {
            "bgm_style": "clean_minimal",
            "master_profile": "editorial_cinema",
            "sfx_policy": pacing,
            "sfx_cues": [],
        },
    }

    return _write_scaffold(proj, storyboard, write, overwrite_scenes_js, compiled=False)


def _write_scaffold(proj: Path, storyboard: dict[str, Any], write: bool,
                    overwrite_scenes_js: bool, *, compiled: bool) -> dict[str, Any]:
    scenes = storyboard["scenes"]
    sb_path = proj / "storyboard.json"
    scenes_js_path = proj / "scenes.js"
    scenes_css_path = proj / "scenes.css"
    written_files: list[str] = []

    if write:
        if not compiled:
            sb_path.write_text(json.dumps(storyboard, ensure_ascii=False, indent=2), encoding="utf-8")
            written_files.append(str(sb_path))
        if overwrite_scenes_js or not scenes_js_path.is_file():
            if compiled:
                from .visual_script import _build_guided_scenes_js
                code = _build_guided_scenes_js({"project": proj.name, "shots": scenes})
            else:
                code = _build_starter_scenes_js(scenes)
            scenes_js_path.write_text(code, encoding="utf-8")
            written_files.append(str(scenes_js_path))
        if overwrite_scenes_js or not scenes_css_path.is_file():
            scenes_css_path.write_text(_build_starter_scenes_css(), encoding="utf-8")
            written_files.append(str(scenes_css_path))

    return {
        "project": proj.name,
        "storyboard_path": str(sb_path),
        "scenes_js_path": str(scenes_js_path),
        "scenes_css_path": str(scenes_css_path),
        "scenes_count": len(scenes),
        "media_clips_count": len(storyboard.get("media_clips") or []),
        "compiled": compiled,
        "written_files": written_files,
        "storyboard": storyboard,
    }
