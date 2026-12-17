"""前置可读分镜表生成器（Storyboard Plan Gate）。

在进入全量 JSON 编写、定制动效或最终渲染前，输出一张人眼一眼就能审阅并点菜修改的
Markdown 分镜表 `storyboard_plan.md`（及结构化 `storyboard_plan.json`）：
- 若项目已编写 `storyboard.json`，精确展开每一幕的时间段、对应口播原话、人像模式、B-roll/自有实录、动效组件、文案摘要与音效点；
- 若尚未编写 `storyboard.json`，自动基于 `content_match_plan.json`（或现场调用 `match` 语义拆解）生成初版可读分镜草案，供用户直接增删改后再动工。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .compose import _apply_subtitle_overrides
from .config import resolve_canvas_size
from .matcher import analyze_content_slots


def _fmt_tc(sec: float) -> str:
    s = max(0.0, float(sec))
    m = int(s // 60)
    r = s - m * 60
    return f"{m:02d}:{r:04.1f}"


def _esc_md(text: str) -> str:
    return str(text or "").replace("|", "\\|").replace("\n", " ").strip()


def _said_in_range(subtitles: list[dict[str, Any]], start: float, end: float) -> str:
    hits: list[str] = []
    for sub in subtitles:
        st = float(sub.get("start", 0.0))
        ed = float(sub.get("end", 0.0))
        mid = (st + ed) * 0.5
        if (start - 0.15 <= mid <= end + 0.15) or (st < end and ed > start and min(ed, end) - max(st, start) >= 0.35):
            txt = str(sub.get("text", "")).strip()
            if txt and txt not in hits:
                hits.append(txt)
    joined = " / ".join(hits)
    return joined if len(joined) <= 68 else (joined[:66] + "…")


def _summarize_scene_data(sc: dict[str, Any]) -> str:
    d = sc.get("data") if isinstance(sc.get("data"), dict) else {}
    parts: list[str] = []
    for key in ("title", "brand_title", "model", "heading", "headline", "metric", "value_text", "subtitle", "badge", "quote"):
        val = d.get(key)
        if isinstance(val, str) and val.strip():
            parts.append(val.strip())
        elif isinstance(val, (int, float)):
            parts.append(str(val))
        if len(parts) >= 2:
            break
    if not parts:
        for key in ("items", "cards", "steps", "rows", "bullets", "pills"):
            val = d.get(key)
            if isinstance(val, list) and val:
                first = val[0]
                if isinstance(first, str):
                    parts.append(f"{first}等{len(val)}项")
                elif isinstance(first, dict):
                    lbl = first.get("title") or first.get("text") or first.get("label") or first.get("name") or ""
                    parts.append(f"{lbl}等{len(val)}项" if lbl else f"{len(val)}项要点")
                break
    out = " · ".join(parts)
    return out if len(out) <= 44 else (out[:42] + "…")


def _person_mode_at(person_kfs: list[dict[str, Any]], t: float) -> str:
    if not person_kfs:
        return "真人默认"
    cur = person_kfs[0]
    for kf in person_kfs:
        if t >= float(kf.get("t", 0.0)) - 0.05:
            cur = kf
        else:
            break
    mode = str(cur.get("mode", "full"))
    zoom = float(cur.get("zoom", 1.0))
    layout = str(cur.get("layout", ""))
    mapping = {
        "full": "真人立卡" if layout == "card" else "真人全屏",
        "panel": "侧边主讲舱",
        "pip": "小窗画中画",
        "hidden": "纯画面(隐人像)",
    }
    label = mapping.get(mode, mode)
    if zoom > 1.03:
        label += f" + 推镜{zoom:.2f}×"
    return label


def _clips_in_range(media_clips: list[dict[str, Any]], start: float, end: float) -> list[str]:
    tags: list[str] = []
    for c in media_clips:
        cs = float(c.get("start", 0.0))
        ce = float(c.get("end", 0.0))
        if ce > start + 0.05 and cs < end - 0.05:
            src = Path(str(c.get("src", ""))).name
            mtype = str(c.get("media_type", "media"))
            layout = str(c.get("layout", "overlay"))
            frame = f"/{c.get('frame')}" if c.get("frame") else ""
            tags.append(f"{mtype}({layout}{frame}): {src}")
    return tags


def _sfx_in_range(sfx_cues: list[dict[str, Any]], start: float, end: float) -> list[str]:
    hits: list[str] = []
    for cue in sfx_cues:
        t = float(cue.get("t", cue.get("time", -1.0)))
        if start - 0.15 <= t <= end + 0.15:
            name = str(cue.get("sfx", cue.get("name", ""))).strip()
            if name:
                hits.append(f"{name}@{t:.1f}s")
    return hits


def build_storyboard_plan(
    project_dir: str | Path,
    *,
    pacing: str = "curated",
    aesthetic: str | None = None,
    aspect: str | None = None,
    write: bool = True,
) -> dict[str, Any]:
    """生成可供用户审阅、批注、确认的可读分镜表 storyboard_plan.md 与 storyboard_plan.json。"""
    proj = Path(project_dir).resolve()
    sb_path = proj / "storyboard.json"
    sub_path = proj / "subtitles.json"
    match_path = proj / "content_match_plan.json"
    resolved_ep_path = proj / "edit_plan.resolved.json"

    subtitles: list[dict[str, Any]] = []
    if sub_path.is_file():
        subtitles = json.loads(sub_path.read_text(encoding="utf-8"))

    rows: list[dict[str, Any]] = []
    source_mode = "draft_from_transcript"
    meta_summary: dict[str, Any] = {
        "aspect": aspect or "16:9",
        "art_direction": aesthetic or "自由原创画布（按文案与素材现场设计）",
        "pacing": pacing,
        "no_presenter": False,
    }

    if sb_path.is_file():
        source_mode = "storyboard"
        sb = json.loads(sb_path.read_text(encoding="utf-8"))
        meta = sb.get("meta") or {}
        cw, ch, is_portrait = resolve_canvas_size(meta)
        subtitles = _apply_subtitle_overrides(subtitles, sb.get("subtitle_overrides") or {})
        audio_cfg = sb.get("audio") or {}
        meta_summary = {
            "aspect": "9:16" if is_portrait else "16:9",
            "resolution": f"{cw}x{ch}",
            "art_direction": str(meta.get("art_direction") or meta.get("visual_direction") or "自由原创画布"),
            "editing_style": str(meta.get("editing_style") or ""),
            "pacing": str(audio_cfg.get("sfx_policy", pacing)),
            "no_presenter": bool(meta.get("no_presenter", False)),
            "brand": str(meta.get("brand", "")),
            "subtitle_style": str((meta.get("subtitle") or {}).get("style") or meta.get("subtitle_style")
                                  or (meta.get("style_contract") or {}).get("subtitle_style") or "capsule_dark"),
        }
        no_edit_notes = meta.get("no_edit") if isinstance(meta.get("no_edit"), list) else []
        person_kfs = sorted(sb.get("person") or [], key=lambda x: float(x.get("t", 0.0)))
        media_clips = sb.get("media_clips") or []
        sfx_cues = audio_cfg.get("sfx_cues") or []
        scenes = sorted(sb.get("scenes") or [], key=lambda x: float(x.get("start", 0.0)))

        for idx, sc in enumerate(scenes, start=1):
            st = float(sc.get("start", 0.0))
            ed = float(sc.get("end", st))
            mid = (st + ed) * 0.5
            scene_key = str(
                sc.get("renderer")
                or sc.get("scene")
                or sc.get("id")
                or sc.get("html")
                or sc.get("html_src")
                or sc.get("template")
                or f"scene_{idx:02d}"
            ).strip()
            scene_desc = str(sc.get("visual_brief") or sc.get("title") or scene_key).strip()
            person_desc = "纯混剪无出镜" if meta_summary["no_presenter"] else _person_mode_at(person_kfs, mid)
            clip_tags = _clips_in_range(media_clips, st, ed)
            sfx_tags = _sfx_in_range(sfx_cues, st, ed)
            if sc.get("sfx"):
                sfx_tags.insert(0, str(sc["sfx"]))

            anchor_word = str(sc.get("anchor_word") or sc.get("at") or "").strip()
            sentence_type = str(sc.get("sentence_type") or "").strip()
            why_note = str(sc.get("why") or "").strip()
            said_txt = _said_in_range(subtitles, st, ed)
            if anchor_word and anchor_word in said_txt:
                said_txt = said_txt.replace(anchor_word, f"**{anchor_word}**", 1)
            elif anchor_word:
                said_txt = f"{said_txt}（挂词：**{anchor_word}**）" if said_txt else f"挂词：**{anchor_word}**"
            visual_note = _summarize_scene_data(sc)
            editorial_bits = [x for x in (sentence_type, why_note) if x]
            if editorial_bits:
                editorial_str = " · ".join(editorial_bits)
                visual_note = f"{visual_note} | {editorial_str}" if visual_note else editorial_str

            rows.append(
                {
                    "shot": idx,
                    "start": round(st, 2),
                    "end": round(ed, 2),
                    "duration": round(max(0.0, ed - st), 2),
                    "said": said_txt,
                    "anchor_word": anchor_word,
                    "sentence_type": sentence_type,
                    "why": why_note,
                    "person": person_desc,
                    "media": clip_tags,
                    "scene": scene_key,
                    "scene_title": scene_desc,
                    "visual_note": visual_note,
                    "sfx": sfx_tags,
                }
            )
    else:
        no_edit_notes = []
        slots: list[dict[str, Any]] = []
        if resolved_ep_path.is_file():
            source_mode = "edit_plan_resolved"
            ep_data = json.loads(resolved_ep_path.read_text(encoding="utf-8"))
            ep_style = str(ep_data.get("style") or "").strip()
            if ep_style:
                meta_summary["editing_style"] = ep_style
            no_edit_notes = ep_data.get("no_edit") if isinstance(ep_data.get("no_edit"), list) else []
            ep_dur = float(ep_data.get("duration") or 0.0)
            ep_events = [
                e for e in (ep_data.get("events") or [])
                if isinstance(e, dict) and str(e.get("layer") or "base") != "sound"
            ]
            base_events = [e for e in ep_events if str(e.get("layer") or "base") == "base"] or ep_events
            base_events.sort(key=lambda x: float(x.get("t", 0.0)))
            for idx, ev in enumerate(base_events, start=1):
                st = float(ev.get("t", 0.0))
                if ev.get("end") is not None:
                    ed = float(ev["end"])
                elif idx < len(base_events):
                    ed = float(base_events[idx].get("t", st + 3.0))
                else:
                    ed = max(st + 2.0, ep_dur)
                scene_key = f"s{idx:02d}"
                anchor_word = str(ev.get("at") or "").strip()
                said_txt = str(ev.get("sentence_text") or _said_in_range(subtitles, st, ed)).strip()
                if anchor_word and anchor_word in said_txt:
                    said_txt = said_txt.replace(anchor_word, f"**{anchor_word}**", 1)
                elif anchor_word:
                    said_txt = f"{said_txt}（挂词：**{anchor_word}**）" if said_txt else f"挂词：**{anchor_word}**"
                why_note = str(ev.get("why") or "").strip()
                show_note = str(ev.get("show") or "").strip()
                note_bits = [x for x in (show_note, why_note) if x]
                sfx_hits = [
                    str(se.get("show") or se.get("prim") or "sfx")
                    for se in (ep_data.get("events") or [])
                    if isinstance(se, dict)
                    and str(se.get("layer") or "") == "sound"
                    and st - 0.2 <= float(se.get("t", -9.0)) <= ed + 0.2
                ]
                rows.append(
                    {
                        "shot": idx,
                        "start": round(st, 2),
                        "end": round(max(st + 0.4, ed), 2),
                        "duration": round(max(0.4, ed - st), 2),
                        "said": said_txt,
                        "anchor_word": anchor_word,
                        "why": why_note,
                        "person": "按剪辑计划切换",
                        "media": [],
                        "scene": scene_key,
                        "scene_title": show_note or "待 AI 原创画面设计",
                        "visual_note": " | ".join(note_bits) if note_bits else str(ev.get("prim") or "editplan"),
                        "sfx": sfx_hits,
                    }
                )
        elif match_path.is_file():
            source_mode = "content_match_plan"
            mdata = json.loads(match_path.read_text(encoding="utf-8"))
            slots = mdata.get("slots") or []
            meta_summary["pacing"] = str(mdata.get("pacing", pacing))
        elif subtitles:
            slots = analyze_content_slots(subtitles, pacing=pacing)
        else:
            raise FileNotFoundError(
                f"未找到 storyboard.json、edit_plan.resolved.json、content_match_plan.json 或 subtitles.json（项目: {proj}），请先运行 prep。"
            )

        for idx, sl in enumerate(slots, start=1):
            st = float(sl.get("start", 0.0))
            ed = float(sl.get("end", st))
            intent = sl.get("visual_intent") or sl.get("recommended_effect") or {}
            intent_id = str(intent.get("intent") or f"s{idx:02d}")
            intent_brief = str(intent.get("brief") or "按本句语义自由原创构图")
            cands = sl.get("matched_candidates") or {}
            media_tags: list[str] = []
            for oh in cands.get("own_hits") or []:
                media_tags.append(f"自有({oh.get('kind', 'media')}): {Path(str(oh.get('file', ''))).name}")
            if not media_tags:
                for v in (cands.get("videos") or [])[:1]:
                    media_tags.append(f"视频: {Path(str(v)).name}")
                for im in (cands.get("images") or [])[:1]:
                    media_tags.append(f"图片: {Path(str(im)).name}")
            if cands.get("receipt"):
                media_tags.append(f"网页证据: {Path(str(cands['receipt'])).name}")

            person_desc = "真人出镜" if idx in (1, len(slots)) else ("真人伴讲/侧边" if media_tags else "真人/自由画面交替")
            sfx_name = str(sl.get("recommended_sfx") or intent.get("sfx") or "")
            rows.append(
                {
                    "shot": idx,
                    "start": round(st, 2),
                    "end": round(ed, 2),
                    "duration": round(max(0.0, ed - st), 2),
                    "said": str(sl.get("text") or _said_in_range(subtitles, st, ed)),
                    "person": person_desc,
                    "media": media_tags,
                    "scene": f"s{idx:02d}_{intent_id}",
                    "scene_title": intent_brief,
                    "visual_note": f"语义方向: {', '.join(sl.get('semantic_clusters') or ['通用'])}",
                    "sfx": [sfx_name] if sfx_name else [],
                }
            )

    total_dur = round(max((r["end"] for r in rows), default=0.0), 2)
    distinct_scenes = len({r["scene"] for r in rows})

    style_tag = f" | **剪辑节奏预设**：`{meta_summary['editing_style']}`" if meta_summary.get("editing_style") else ""
    md_lines = [
        f"# 分镜策划表 · {proj.name}",
        "",
        f"> **数据来源**：`{source_mode}` | **画幅**：`{meta_summary['aspect']}` | **美术方向**：{meta_summary['art_direction']}{style_tag} | **节奏档位**：`{meta_summary['pacing']}` | **总镜数**：{len(rows)} 镜（{distinct_scenes} 幕独立构图，总时长 {total_dur:.1f}s）",
        "",
        "| 镜号 | 时间段 (时长) | 对应口播原话 | 人像 & 实拍素材层 | 自由画面构图与动态设想 | 音效点 |",
        "| :---: | :---: | :--- | :--- | :--- | :--- |",
    ]
    for r in rows:
        tc_cell = f"`{_fmt_tc(r['start'])}–{_fmt_tc(r['end'])}` ({r['duration']:.1f}s)"
        layer_parts = [r["person"]]
        if r["media"]:
            layer_parts.append("<br>".join(_esc_md(m) for m in r["media"]))
        layer_cell = "<br>".join(layer_parts)
        fx_cell = f"**{_esc_md(r['scene_title'])}** (`{r['scene']}`)"
        if r["visual_note"]:
            fx_cell += f"<br>_{_esc_md(r['visual_note'])}_"
        sfx_cell = ", ".join(f"`{s}`" for s in r["sfx"]) if r["sfx"] else "留白"
        md_lines.append(
            f"| #{r['shot']:02d} | {tc_cell} | {_esc_md(r['said']) or '（过渡）'} | {layer_cell} | {fx_cell} | {sfx_cell} |"
        )

    if no_edit_notes:
        md_lines.extend(["", "### 故意不剪的留白句（`no_edit`）"])
        for item in no_edit_notes:
            if isinstance(item, dict):
                md_lines.append(f"- 「{_esc_md(item.get('at', ''))}」：{_esc_md(item.get('why', '陪衬/呼吸留白'))}")
            else:
                md_lines.append(f"- {_esc_md(item)}")

    md_lines.extend(
        [
            "",
            "---",
            "### 确认与修改说明（确认后再进入包装渲染）",
            "- 回复 **「确认分镜」**：立即锁定此分镜表进入包装与预览；",
            "- 如需调整，直接按镜号点菜，例如：`#03 换成左右对比卡 saas_compare_flow`、`#05 去掉动效保留真人全屏`、`#02 到 #03 之间加一个重音砸屏`。",
            "",
        ]
    )

    plan_md = proj / "storyboard_plan.md"
    plan_json = proj / "storyboard_plan.json"
    payload = {
        "project": proj.name,
        "source_mode": source_mode,
        "meta": meta_summary,
        "total_duration": total_dur,
        "shots_count": len(rows),
        "distinct_scenes": distinct_scenes,
        "shots": rows,
        "plan_md_path": str(plan_md),
        "plan_json_path": str(plan_json),
    }

    if write:
        plan_md.write_text("\n".join(md_lines), encoding="utf-8")
        plan_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    return payload
