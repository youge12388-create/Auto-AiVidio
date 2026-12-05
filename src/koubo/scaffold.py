"""高定三层混合制分镜骨架生成器（Storyboard Scaffold）。

目标：把机械性的时间轴切分、三层混合制配比、短片 4–6 套组件收束、
SHA-256 素材防复用分配、人像机位节奏、BGM 与多样化 Foley 音效配置
一次性由确定性 Python 生成为合法的 `storyboard.json` 底稿，
同时打上 `meta._needs_polish = true` 与待审片 `visual_reviews` 占位标记，
经由 QA 门禁强制要求导演完成审片打分与文案精修后再渲染，实现“省 Token 不降质”。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .config import resolve_canvas_size
from .matcher import analyze_content_slots
from .probe import probe_video
from .schema import build_template_seed_data, get_template_schema

_VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm"}
_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

# 按美学母版定制的核心 5-6 套高定组件池（避免短片特效大杂烩）
_AESTHETIC_PALETTES: dict[str, list[str]] = {
    "saas_violet": [
        "floating_wing_badges",
        "saas_compare_flow",
        "saas_hero_metric",
        "vision_curved_terminal_3d",
        "bento_glass_stack_3d",
        "saas_receipt_verdict",
    ],
    "editorial_mono": [
        "floating_wing_badges",
        "editorial_stat_sheet",
        "prism_metric_monolith_3d",
        "shader_tyndall_reveal",
        "saas_receipt_verdict",
        "atelier_title_plate",
    ],
    "wallstreet_gold": [
        "floating_wing_badges",
        "prism_metric_monolith_3d",
        "cinema_stage_chart",
        "bento_glass_stack_3d",
        "editorial_stat_sheet",
        "stamp_verdict_seal",
    ],
    "cinema_atelier": [
        "atelier_title_plate",
        "floating_wing_badges",
        "shader_tyndall_reveal",
        "vision_curved_terminal_3d",
        "cinema_stage_chart",
        "stamp_verdict_seal",
    ],
    "cyber_prism": [
        "ar_spatial_orbit_3d",
        "vision_curved_terminal_3d",
        "bento_glass_stack_3d",
        "prism_metric_monolith_3d",
        "spatial_carousel_deck_3d",
        "saas_receipt_verdict",
    ],
}

# 多样化真实 CC0 Foley 音效轮换池（确保单类占比 < 50%，避免单一音效刷屏）
_SFX_ROTATION = [
    "soft_thud",
    "page_flip",
    "wood_tap",
    "pop_card",
    "ui_click",
    "pen_click",
    "whoosh_cut",
    "glass_ting",
    "success_chord",
    "highlight_chime",
]


def _sha256_short(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _discover_project_media(proj: Path) -> list[dict[str, Any]]:
    """按自有素材优先顺序扫描项目已有视频/图片/网页证据并计算 SHA-256。"""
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
            if not fp.is_file():
                continue
            ext = fp.suffix.lower()
            if ext not in _VIDEO_EXTS and ext not in _IMAGE_EXTS:
                continue
            if fp.name.startswith("."):
                continue
            sha = _sha256_short(fp)
            if sha in seen_sha:
                continue
            seen_sha.add(sha)
            rel = fp.relative_to(proj).as_posix()
            is_vid = ext in _VIDEO_EXTS
            dur = 0.0
            w, h = 0, 0
            if is_vid:
                try:
                    info = probe_video(fp)
                    dur = float(info.get("duration") or 0.0)
                    w = int(info.get("width") or 0)
                    h = int(info.get("height") or 0)
                except Exception:
                    dur = 4.0
            media_type = "video" if is_vid else ("receipt" if source_tag == "receipts" else "photo")
            found.append(
                {
                    "rel": rel,
                    "abs": str(fp),
                    "sha256": sha,
                    "source": source_tag,
                    "media_type": media_type,
                    "priority": prio,
                    "duration": round(dur, 2),
                    "width": w,
                    "height": h,
                }
            )

    # 优先自有真视频 > 外部真视频 > 自有静图 > 其他静图 > 网页证据
    found.sort(key=lambda x: (x["priority"], 0 if x["media_type"] == "video" else 1, x["rel"]))
    return found


def _said_in_span(subtitles: list[dict[str, Any]], start: float, end: float) -> str:
    hits: list[str] = []
    for sub in subtitles:
        st = float(sub.get("start", 0.0))
        ed = float(sub.get("end", 0.0))
        mid = (st + ed) * 0.5
        if (start - 0.12 <= mid <= end + 0.12) or (st < end and ed > start and min(ed, end) - max(st, start) >= 0.3):
            txt = str(sub.get("text", "")).strip()
            if txt and txt not in hits:
                hits.append(txt)
    return "，".join(hits)


def _normalize_slot_windows(slots: list[dict[str, Any]], duration: float) -> list[dict[str, Any]]:
    """把语义槽位修整为首尾无缝衔接 [0.0, duration]、单镜时长 2.6s~8.0s 的标准镜头序列。"""
    if not slots:
        step = max(3.5, min(6.5, duration / max(3, int(round(duration / 5.0)))))
        cur = 0.0
        out: list[dict[str, Any]] = []
        while cur < duration - 0.5:
            ed = min(duration, cur + step)
            if duration - ed < 2.2:
                ed = duration
            out.append({"start": round(cur, 2), "end": round(ed, 2), "text": "", "cluster": "general"})
            cur = ed
        return out

    cleaned: list[dict[str, Any]] = []
    for sl in slots:
        st = max(0.0, float(sl.get("start", 0.0)))
        ed = min(duration, float(sl.get("end", st)))
        if ed <= st + 0.2:
            continue
        cleaned.append(dict(sl, start=st, end=ed))

    if not cleaned:
        return [{"start": 0.0, "end": round(duration, 2), "text": "", "cluster": "general"}]

    cleaned.sort(key=lambda x: x["start"])
    cleaned[0]["start"] = 0.0
    for i in range(len(cleaned) - 1):
        mid = round((cleaned[i]["end"] + cleaned[i + 1]["start"]) * 0.5, 2)
        cleaned[i]["end"] = mid
        cleaned[i + 1]["start"] = mid
    cleaned[-1]["end"] = round(duration, 2)

    # 合并过短尾镜（< 2.0s）
    merged: list[dict[str, Any]] = []
    for item in cleaned:
        if merged and (item["end"] - item["start"]) < 2.0:
            merged[-1]["end"] = item["end"]
            extra_txt = str(item.get("text") or "").strip()
            if extra_txt:
                merged[-1]["text"] = (str(merged[-1].get("text") or "") + "，" + extra_txt).strip("，")
        else:
            merged.append(item)

    # 切分超长单镜（> 8.5s），防止 QA static_stretch
    final_slots: list[dict[str, Any]] = []
    for item in merged:
        dur = item["end"] - item["start"]
        if dur <= 8.5:
            final_slots.append(item)
            continue
        parts = max(2, int(round(dur / 5.5)))
        chunk = dur / parts
        for p in range(parts):
            s0 = round(item["start"] + p * chunk, 2)
            e0 = round(item["end"] if p == parts - 1 else (item["start"] + (p + 1) * chunk), 2)
            sub_item = dict(item, start=s0, end=e0)
            final_slots.append(sub_item)

    return final_slots


def _choose_template_for_slot(
    slot: dict[str, Any],
    idx: int,
    total: int,
    pool: list[str],
    prev_tpl: str,
    is_short: bool,
) -> str:
    """按美学母版组件池与语义簇选模板，保证短片收束在 4-6 套且相邻不重复。"""
    rec = str(((slot.get("recommended_effect") or {}).get("template")) or "").strip()
    if idx == 0:
        if rec == "ar_spatial_orbit_3d":
            return "ar_spatial_orbit_3d"
        cand = "floating_wing_badges" if "floating_wing_badges" in pool else pool[0]
        return cand
    if idx == total - 1:
        for tail_pref in ("saas_receipt_verdict", "stamp_verdict_seal", "atelier_title_plate", "floating_wing_badges"):
            if tail_pref in pool and tail_pref != prev_tpl:
                return tail_pref

    if rec in pool and rec != prev_tpl:
        return rec
    if not is_short and rec and get_template_schema(rec) and rec != prev_tpl:
        return rec

    for offset in range(len(pool)):
        cand = pool[(idx + offset) % len(pool)]
        if cand != prev_tpl:
            return cand
    return pool[0]


def generate_storyboard_scaffold(
    project_dir: str | Path,
    *,
    aesthetic: str = "saas_violet",
    aspect: str = "16:9",
    pacing: str = "curated",
    brand: str = "",
    no_presenter: bool = False,
    overwrite: bool = False,
) -> dict[str, Any]:
    """一键生成合规三层混合制 `storyboard.json` 底稿（带 `_needs_polish` 质量门禁）。"""
    proj = Path(project_dir).resolve()
    sb_path = proj / "storyboard.json"
    if sb_path.is_file() and not overwrite:
        raise FileExistsError(f"{sb_path} 已存在；如需重新生成底稿，请加 --overwrite。")

    cut_path = proj / "cut.mp4"
    probe_path = proj / "probe.json"
    sub_path = proj / "subtitles.json"
    match_path = proj / "content_match_plan.json"

    subtitles: list[dict[str, Any]] = []
    if sub_path.is_file():
        subtitles = json.loads(sub_path.read_text(encoding="utf-8"))

    duration = 0.0
    if cut_path.is_file():
        duration = float(probe_video(cut_path)["duration"])
    elif probe_path.is_file():
        duration = float(json.loads(probe_path.read_text(encoding="utf-8")).get("duration") or 0.0)
    elif subtitles:
        duration = max(float(s.get("end", 0.0)) for s in subtitles)
    if duration <= 0.5:
        raise FileNotFoundError(f"无法确定项目时长（缺少 cut.mp4 / probe.json / subtitles.json）：{proj}")

    is_short = duration < 60.0
    meta_probe = {"aspect": aspect}
    cw, ch, is_portrait = resolve_canvas_size(meta_probe)

    raw_slots: list[dict[str, Any]] = []
    if match_path.is_file():
        mdata = json.loads(match_path.read_text(encoding="utf-8"))
        raw_slots = mdata.get("slots") or []
    elif subtitles:
        raw_slots = analyze_content_slots(subtitles, pacing=pacing)

    slots = _normalize_slot_windows(raw_slots, duration)
    for sl in slots:
        if not str(sl.get("text") or "").strip() and subtitles:
            sl["text"] = _said_in_span(subtitles, sl["start"], sl["end"])

    media_pool = _discover_project_media(proj)
    pool = list(_AESTHETIC_PALETTES.get(aesthetic, _AESTHETIC_PALETTES["saas_violet"]))

    # 规划每一镜：人像模式 + B-roll 分配（零 SHA-256 复用）+ 舞台原语
    n = len(slots)
    person_kfs: list[dict[str, Any]] = []
    media_clips: list[dict[str, Any]] = []
    scenes: list[dict[str, Any]] = []
    used_media_rels: set[str] = set()
    used_templates: list[str] = []

    available_videos = [m for m in media_pool if m["media_type"] == "video"]
    available_photos = [m for m in media_pool if m["media_type"] in ("photo", "receipt")]

    # 计算哪些中段镜号适合承载真实素材（避开首镜开场立卡与尾镜收尾定论，优先中段高光）
    mid_indices = list(range(1, max(1, n - 1))) if n >= 3 else list(range(n))
    # 尽量将视频与静图均匀分散在中段，确保真视频占比与混合制配比健康
    media_slot_map: dict[int, dict[str, Any]] = {}
    vid_cursor = 0
    photo_cursor = 0

    for rank, slot_idx in enumerate(mid_indices):
        if vid_cursor < len(available_videos):
            media_slot_map[slot_idx] = available_videos[vid_cursor]
            vid_cursor += 1
        elif photo_cursor < len(available_photos) and (rank % 2 == 1 or len(available_videos) == 0):
            # 限制网页证据总时长不超过 20%
            cand_p = available_photos[photo_cursor]
            if cand_p["media_type"] == "receipt":
                rec_dur = sum(
                    slots[k]["end"] - slots[k]["start"]
                    for k, m in media_slot_map.items()
                    if m["media_type"] == "receipt"
                )
                if (rec_dur + (slots[slot_idx]["end"] - slots[slot_idx]["start"])) / max(duration, 1.0) > 0.22:
                    photo_cursor += 1
                    continue
            media_slot_map[slot_idx] = cand_p
            photo_cursor += 1

    # 若单段自有视频很长（>= 10s）且项目中只有 1 个视频，可非重叠切分第二个时间段以覆盖更多真视频占比
    if len(available_videos) == 1 and available_videos[0]["duration"] >= 10.0 and len(mid_indices) >= 3:
        extra_slot = next((idx for idx in reversed(mid_indices) if idx not in media_slot_map), None)
        if extra_slot is not None:
            v0 = available_videos[0]
            first_slot = next((k for k, m in media_slot_map.items() if m["rel"] == v0["rel"]), None)
            first_dur = (slots[first_slot]["end"] - slots[first_slot]["start"]) if first_slot is not None else 4.0
            trim_s = round(min(v0["duration"] - 2.5, max(first_dur + 0.8, v0["duration"] * 0.5)), 2)
            if trim_s > first_dur + 0.3 and v0["duration"] - trim_s >= 2.2:
                media_slot_map[extra_slot] = dict(v0, _trim_start=trim_s)

    prev_person_mode = ""

    for idx, sl in enumerate(slots):
        st = float(sl["start"])
        ed = float(sl["end"])
        dur_sc = max(0.5, ed - st)
        said = str(sl.get("text") or "").strip()
        m_item = media_slot_map.get(idx)

        # 1. 决定人像机位模式（确保三层混合：首尾立卡出镜、实拍段侧边主讲舱、部分抽象段隐人像）
        if no_presenter:
            p_mode = "hidden"
        elif idx == 0 or idx == n - 1:
            p_mode = "full"
        elif m_item is not None:
            p_mode = "panel" if not is_portrait else "hidden"
        elif idx % 3 == 2:
            p_mode = "full"
        elif idx % 2 == 1:
            p_mode = "panel" if not is_portrait else "hidden"
        else:
            p_mode = "hidden"

        # 写入人像关键帧（避免 <0.7s 闪现）
        if p_mode != prev_person_mode or idx == 0:
            if p_mode == "full":
                kf: dict[str, Any] = (
                    {"t": round(st, 2), "mode": "full", "zoom": 1.0, "dur": 0.01 if idx == 0 else 0.22}
                    if is_portrait
                    else {
                        "t": round(st, 2),
                        "mode": "full",
                        "layout": "card",
                        "align": "left",
                        "x": 110,
                        "y": 114,
                        "height": 792,
                        "zoom": 1.0,
                        "dur": 0.01 if idx == 0 else 0.24,
                    }
                )
            elif p_mode == "panel":
                kf = {"t": round(st, 2), "mode": "panel", "x": 54, "y": 106, "width": 356, "zoom": 1.0, "dur": 0.24}
            else:
                kf = {"t": round(st, 2), "mode": "hidden", "dur": 0.18}
            person_kfs.append(kf)
            prev_person_mode = p_mode

        # 在较长真人立卡段中点插入一次克制 Punch Zoom（1.13×）
        if p_mode == "full" and dur_sc >= 3.2 and not no_presenter:
            pz_t = round(st + dur_sc * 0.55, 2)
            if pz_t - st >= 0.9 and ed - pz_t >= 0.9:
                pz_kf = dict(person_kfs[-1], t=pz_t, zoom=1.13)
                pz_kf.pop("dur", None)
                person_kfs.append(pz_kf)

        # 2. 若本镜分配了真实素材，写入 media_clips
        clip_added = False
        if m_item is not None:
            is_own = m_item["source"] == "own"
            is_vid = m_item["media_type"] == "video"
            if is_portrait:
                clip_layout = "full"
                clip_box = [60, 260, 960, 620]
            else:
                clip_layout = "right_panel" if p_mode == "panel" else "full"
                clip_box = [452, 200, 1412, 712] if clip_layout == "right_panel" else [160, 150, 1600, 760]

            clip_obj: dict[str, Any] = {
                "id": f"clip_{idx + 1:02d}_{Path(m_item['rel']).stem[:20]}",
                "src": m_item["rel"],
                "media_type": m_item["media_type"],
                "source": m_item["source"],
                "layout": clip_layout,
                "box": clip_box,
                "start": round(st, 2),
                "end": round(ed, 2),
                "fade_in": 0.16,
                "fade_out": 0.16,
            }
            if is_vid:
                clip_obj["trim_start"] = float(m_item.get("_trim_start", 0.0))
                clip_obj["loop"] = bool(m_item["duration"] > 0 and m_item["duration"] < dur_sc)
            else:
                clip_obj["ken_burns"] = {"zoom_rate": 0.015, "pan": "center"}
            if is_own:
                clip_obj["frame"] = "saas_window"
                clip_obj["crop_pct"] = [0.08, 0.045, 0.0, 0.0]
                clip_obj["window_title"] = Path(m_item["rel"]).stem
                clip_obj["status_badge"] = "LIVE · 实机实录"
                clip_obj["radius"] = 20
            media_clips.append(clip_obj)
            used_media_rels.add(m_item["rel"])
            clip_added = True

        # 3. 决定是否挂载动态舞台原语（全屏或侧边实机大窗已承载画面时跳过重叠信息图，保持清爽无遮挡）
        if clip_added and (is_portrait or p_mode in ("hidden", "panel")):
            continue

        last_scene_tpl = scenes[-1]["template"] if scenes else ""
        tpl = _choose_template_for_slot(sl, idx, n, pool, last_scene_tpl, is_short=is_short)
        used_templates.append(tpl)

        sc_schema = get_template_schema(tpl) or {}
        rec_theme = str(sc_schema.get("recommended_theme") or "light")
        # 形成深浅双色温呼吸
        if rec_theme == "split":
            theme = "split"
        elif idx == 0:
            theme = "light" if aesthetic in ("saas_violet", "editorial_mono") else "dark"
        else:
            theme = "dark" if (idx % 3 == 2 or rec_theme == "dark") else "light"

        layout_right = (not is_portrait) and (p_mode == "panel")
        # 若本镜已通过 media_clips 展示素材，则舞台不重复引用同一图片
        seed_data = build_template_seed_data(
            tpl,
            said=said,
            start=st,
            end=ed,
            layout_right=layout_right,
            image_path=None,
            shot_idx=idx + 1,
        )
        scene_entry: dict[str, Any] = {
            "start": round(st, 2),
            "end": round(ed, 2),
            "theme": theme,
            "template": tpl,
            "data": seed_data,
        }
        if tpl == "ar_spatial_orbit_3d" and not no_presenter:
            scene_entry["layer"] = "ar_sandwich"
            if not seed_data.get("images") and available_photos:
                seed_data["images"] = [p["rel"] for p in available_photos[:6]]
            # 替换最近的人像关键帧为全屏无框出镜，让 3D 相片云环绕全身
            for k_i in range(len(person_kfs) - 1, -1, -1):
                if abs(float(person_kfs[k_i].get("t", -1.0)) - round(st, 2)) < 0.08:
                    person_kfs[k_i] = {"t": round(st, 2), "mode": "full", "zoom": 1.0, "dur": 0.01 if idx == 0 else 0.22}
                    break
        scenes.append(scene_entry)

    # 4. 章节导航条（按全片切 3-5 段）
    chap_count = min(max(3, n // 2), 5)
    chap_step = max(1, n // chap_count)
    chapters = [
        {"name": f"{ci + 1:02d} 段落{ci + 1}", "start": round(float(slots[min(ci * chap_step, n - 1)]["start"]), 2)}
        for ci in range(chap_count)
    ]

    # 5. 分段 BGM（根据美学母版选曲风）
    bgm_style_map = {
        "saas_violet": ("business_pulse", "tech_groove"),
        "editorial_mono": ("clean_minimal", "business_pulse"),
        "wallstreet_gold": ("business_pulse", "cinematic_epic"),
        "cinema_atelier": ("warm_story", "cinematic_epic"),
        "cyber_prism": ("tech_groove", "cinematic_epic"),
    }
    st_a, st_b = bgm_style_map.get(aesthetic, ("business_pulse", "tech_groove"))
    if duration >= 28.0:
        split_t = round(duration * 0.58, 2)
        bgm_segments = [
            {"start": 0.0, "end": split_t, "style": st_a, "volume": 0.125},
            {"start": split_t, "end": round(duration, 2), "style": st_b, "volume": 0.135},
        ]
    else:
        bgm_segments = [{"start": 0.0, "end": round(duration, 2), "style": st_a, "volume": 0.125}]

    # 6. 多样化克制微音效（按密度档位控制条数，绝不刷屏）
    max_sfx = max(4, int(duration / (2.8 if pacing == "ultra" else (4.2 if pacing == "rich" else 5.5))))
    sfx_cues: list[dict[str, Any]] = []
    for idx, sl in enumerate(slots):
        if len(sfx_cues) >= max_sfx:
            break
        if pacing == "curated" and idx not in (0, n - 1) and (idx % 2 == 1) and idx not in media_slot_map:
            continue
        sfx_name = _SFX_ROTATION[len(sfx_cues) % len(_SFX_ROTATION)]
        sfx_cues.append(
            {
                "t": round(float(sl["start"]) + 0.08, 2),
                "name": sfx_name,
                "volume": 0.68,
                "reason": f"镜#{idx + 1:02d} 转场点睛",
            }
        )

    # 7. 待审片 visual_reviews 占位（强制审片后填 1-5 分与真实评语，不造假分）
    visual_reviews = {
        rel: {
            "score": 0,
            "note": "待审片：查看 output/assets_sheet.jpg 后填写真实 1-5 分与画面评语",
        }
        for rel in sorted(used_media_rels)
    }

    storyboard: dict[str, Any] = {
        "meta": {
            "title": f"{proj.name} · 精剪底稿（待导演精修文案）",
            "aspect": aspect,
            "brand": brand or proj.name.upper(),
            "status_pill": "实测 · 精讲",
            "aesthetic": aesthetic,
            "subtitle_style": "pill",
            "pacing": pacing,
            "width": cw,
            "height": ch,
            "fps": 30,
            "no_presenter": bool(no_presenter),
            "visual_reviews": visual_reviews,
            "_needs_polish": True,
            "_polish_checklist": [
                "1. 查看 output/assets_sheet.jpg，逐条将 visual_reviews 中的 score(1-5) 与 note 替换为真实审片结果",
                "2. 按各镜口播核心观点精炼 scenes[].data 标题/数字/对比项与 chapters 名称（杜绝照抄整句字幕）",
                "3. 核对字幕错别字写入 subtitle_overrides，完成后删除 _needs_polish 与 _polish_checklist",
            ],
        },
        "audio": {
            "voice_denoise": "auto",
            "bgm_volume": 0.13,
            "sfx_volume": 0.21,
            "sfx_policy": pacing,
            "bgm_segments": bgm_segments,
            "sfx_cues": sfx_cues,
        },
        "chapters": chapters,
        "person": person_kfs,
        "media_clips": media_clips,
        "scenes": scenes,
        "subtitle_overrides": {},
    }

    sb_path.write_text(json.dumps(storyboard, ensure_ascii=False, indent=2), encoding="utf-8")
    distinct_tpls = sorted({s["template"] for s in scenes})
    return {
        "storyboard_path": str(sb_path),
        "project": proj.name,
        "duration": round(duration, 2),
        "aspect": aspect,
        "aesthetic": aesthetic,
        "pacing": pacing,
        "scenes_count": len(scenes),
        "media_clips_count": len(media_clips),
        "person_keyframes_count": len(person_kfs),
        "sfx_cues_count": len(sfx_cues),
        "distinct_templates": distinct_tpls,
        "needs_review_assets": sorted(used_media_rels),
    }
