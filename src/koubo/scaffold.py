"""五轴可组合语法分镜骨架生成器（Storyboard Scaffold，Blueprint §3.3 B-3）。

目标：把机械性的时间轴切分、三层混合制配比、分辨率感知自适应画框（`layout:"auto"`）、
叙事极性翻转规划（`polarity_plan`）、视觉句式加权选型 + 项目名种子 1–2 轴变异（防模板锁死）、
SHA-256 素材防复用分配、人像机位节奏与章节吸附 BGM 一次性由确定性 Python 生成为合法的
`storyboard.json` 底稿，并保留 `meta._needs_polish = true` 与待审片 `visual_reviews` 门禁。
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image

from .config import resolve_canvas_size
from .matcher import analyze_content_slots
from .media import DEFAULT_FRAMED_KB_RATE
from .primitives import (
    load_primitive_usage_history,
    rank_primitives_for_slot,
    record_project_primitives,
)
from .probe import probe_video
from .schema import build_template_seed_data, get_template_schema

_VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm"}
_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

# 与 docs/motion-grammar.md 第六节对齐的 6 大跨品类参考配方字典（仅作为起点，由项目名种子变异 1-2 条轴）
_GENRE_RECIPES: dict[str, dict[str, Any]] = {
    "explainer_bipolar": {
        "themes": ["saas_violet", "wallstreet_gold"],
        "start_polarity": "dark",
        "frame_pref": "monitor",
        "motion_feel": "snappy",
        "transition": "curtain_up",
        "master_profile": "viral_explainer",
        "bgm_pair": ("business_pulse", "tech_groove"),
    },
    "science_archive": {
        "themes": ["archival_paper", "warm_studio"],
        "start_polarity": "light",
        "frame_pref": "polaroid",
        "motion_feel": "editorial",
        "transition": "camera_pan",
        "master_profile": "editorial_cinema",
        "bgm_pair": ("warm_story", "clean_minimal"),
    },
    "news_swiss": {
        "themes": ["gallery_white", "editorial_mono"],
        "start_polarity": "light",
        "frame_pref": "browser",
        "motion_feel": "snappy",
        "transition": "curtain_up",
        "master_profile": "viral_explainer",
        "bgm_pair": ("clean_minimal", "business_pulse"),
    },
    "showcase_spatial": {
        "themes": ["cyber_prism", "midnight_blueprint"],
        "start_polarity": "dark",
        "frame_pref": "glass",
        "motion_feel": "snappy",
        "transition": "camera_pan",
        "master_profile": "music_showcase",
        "bgm_pair": ("tech_groove", "cinematic_epic"),
    },
    "product_launch": {
        "themes": ["saas_violet", "gallery_white"],
        "start_polarity": "light",
        "frame_pref": "browser",
        "motion_feel": "playful",
        "transition": "radial_wipe",
        "master_profile": "viral_explainer",
        "bgm_pair": ("tech_groove", "business_pulse"),
    },
    "story_cinema": {
        "themes": ["editorial_mono", "archival_paper"],
        "start_polarity": "dark",
        "frame_pref": "mat",
        "motion_feel": "cinematic",
        "transition": "fade",
        "master_profile": "editorial_cinema",
        "bgm_pair": ("warm_story", "cinematic_epic"),
    },
}

# 全部 64 套舞台组件已迁至 koubo.primitives 平等选角池（不再维护偏斜的少数固定候选池）

_MUTATION_FEELS = ("snappy", "editorial", "playful", "cinematic")
_MUTATION_TRANSITIONS = ("curtain_up", "radial_wipe", "camera_pan", "fade")
_MUTATION_SURFACES_LIGHT = ("clean", "clean_hairline", "paper_grain", "fine_grid", "soft_radial", "editorial_lines")
_MUTATION_SURFACES_DARK = ("soft_glow", "vignette_warm", "deep_glow_grid", "film_grain", "halftone", "dot_grid")


def _sha256_short(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _seed_int(seed_text: str, salt: str = "") -> int:
    digest = hashlib.sha256(f"{seed_text}|{salt}".encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big")


def _discover_project_media(proj: Path) -> list[dict[str, Any]]:
    """按自有素材优先顺序扫描项目已有视频/图片/网页证据，并用 PIL 探测图片真实宽高。"""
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
            else:
                # B-3 修复：用 PIL 探测图片真实像素尺寸（彻底消除 width=0, height=0）
                try:
                    with Image.open(fp) as im:
                        w, h = int(im.size[0]), int(im.size[1])
                except Exception:
                    w, h = 0, 0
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

    merged: list[dict[str, Any]] = []
    for item in cleaned:
        if merged and (item["end"] - item["start"]) < 2.0:
            merged[-1]["end"] = item["end"]
            extra_txt = str(item.get("text") or "").strip()
            if extra_txt:
                merged[-1]["text"] = (str(merged[-1].get("text") or "") + "，" + extra_txt).strip("，")
        else:
            merged.append(item)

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


def _resolve_recipe_for_aesthetic(aesthetic: str, proj_name: str) -> tuple[str, dict[str, Any]]:
    """根据主题匹配参考配方，并用项目名做 1-2 轴确定性变异（防锁死）。"""
    aes = str(aesthetic or "saas_violet").strip().lower()
    recipe_id = "explainer_bipolar"
    for rid, rec in _GENRE_RECIPES.items():
        if aes in rec["themes"]:
            recipe_id = rid
            break
    else:
        keys = list(_GENRE_RECIPES.keys())
        recipe_id = keys[_seed_int(proj_name, "recipe") % len(keys)]

    base = dict(_GENRE_RECIPES[recipe_id])
    # 1-2 轴变异：按项目名确定性偏离动效手感与转场方式/画布底纹
    seed_a = _seed_int(proj_name, "axis_motion")
    seed_b = _seed_int(proj_name, "axis_trans")
    seed_c = _seed_int(proj_name, "axis_surface")

    alt_feels = [f for f in _MUTATION_FEELS if f != base["motion_feel"]]
    mutated_feel = alt_feels[seed_a % len(alt_feels)]
    alt_trans = [t for t in _MUTATION_TRANSITIONS if t != base["transition"]]
    mutated_trans = alt_trans[seed_b % len(alt_trans)]

    base["recipe_id"] = recipe_id
    base["mutated_motion_feel"] = mutated_feel
    base["mutated_transition"] = mutated_trans
    base["mutated_surface"] = {
        "light": _MUTATION_SURFACES_LIGHT[seed_c % len(_MUTATION_SURFACES_LIGHT)],
        "dark": _MUTATION_SURFACES_DARK[seed_c % len(_MUTATION_SURFACES_DARK)],
    }
    return recipe_id, base


def _build_polarity_plan(
    slots: list[dict[str, Any]],
    duration: float,
    start_polarity: str = "dark",
    *,
    single_polarity: bool = False,
) -> list[dict[str, Any]]:
    """按叙事大幕温和规划明暗基调：短片不硬翻，支持 single_polarity 保持统一画风。"""
    n = len(slots)
    first_pol = "light" if str(start_polarity).lower() == "light" else "dark"
    other_pol = "dark" if first_pol == "light" else "light"

    if single_polarity or n < 2 or duration < 35.0:
        return [{"start": 0.0, "end": round(duration, 2), "polarity": first_pol}]

    if duration >= 150.0 and n >= 4:
        # 超长片 4 幕（3 次切换）：钩子 -> 痛点 -> 干货 -> 收尾
        cuts = [0, max(1, n // 4), max(2, n // 2), max(3, (3 * n) // 4), n]
        pols = [first_pol, other_pol, first_pol, other_pol]
    elif duration >= 90.0 and n >= 3:
        # 长片 3 幕（2 次切换）：立论 -> 拆解 -> 收尾
        cuts = [0, max(1, n // 3), max(2, (2 * n) // 3), n]
        pols = [first_pol, other_pol, first_pol]
    else:
        # 35s-89s 温和 2 幕（仅 1 次中段转折，不频繁跳闪）
        cuts = [0, max(1, n // 2), n]
        pols = [first_pol, other_pol]

    plan: list[dict[str, Any]] = []
    for idx_seg, pol in enumerate(pols):
        i0 = cuts[idx_seg]
        i1 = cuts[idx_seg + 1]
        if i0 >= n or i1 <= i0:
            continue
        s0 = round(float(slots[i0]["start"]), 2)
        e0 = round(float(slots[min(i1, n) - 1]["end"]), 2)
        if plan and plan[-1]["polarity"] == pol:
            plan[-1]["end"] = e0
        else:
            plan.append({"start": s0, "end": e0, "polarity": pol})
    if plan:
        plan[0]["start"] = 0.0
        plan[-1]["end"] = round(duration, 2)
    return plan


def _polarity_at(plan: list[dict[str, Any]], t: float) -> str:
    for seg in plan:
        if float(seg["start"]) - 1e-4 <= t <= float(seg["end"]) + 1e-4:
            return str(seg["polarity"])
    return plan[-1]["polarity"] if plan else "dark"


def _choose_template_by_casting(
    slot: dict[str, Any],
    idx: int,
    total: int,
    *,
    duration: float,
    aspect: str,
    global_text: str,
    prev_tpl: str,
    tpl_counts: dict[str, int],
    high_energy_used: int,
    cross_project_usage: dict[str, float],
    proj_name: str,
    motion_boost: str = "standard",
) -> tuple[str, str, list[dict[str, str]], str]:
    """在全部 64 套舞台组件里平等打分选角，返回 (主选模板, 入选理由, 备选列表, 能量档位)。"""
    said = str(slot.get("text") or "").strip()
    cluster = str(slot.get("cluster") or "").strip() or None
    rank_res = rank_primitives_for_slot(
        said,
        slot_idx=idx,
        total_slots=total,
        duration=duration,
        aspect=aspect,
        cluster=cluster,
        global_text=global_text,
        has_media=False,
        allow_sandwich=False,
        prev_tpl=prev_tpl,
        used_in_video=tpl_counts,
        high_energy_used=high_energy_used,
        cross_project_usage=cross_project_usage,
        seed_key=proj_name,
        top_k=3,
        motion_boost=motion_boost,
    )
    sel = rank_res.get("selected") or {}
    tpl = str(sel.get("id") or "title_card")
    why = str(sel.get("why") or "按口播语义匹配")
    energy = str(sel.get("energy") or "low")
    alts = [
        {"template": str(a["id"]), "title": str(a["title"]), "why": str(a["why"])}
        for a in (rank_res.get("alternatives") or [])[:2]
    ]
    return tpl, why, alts, energy


def _build_framed_callout_data(
    clip_obj: dict[str, Any],
    m_item: dict[str, Any],
    said: str,
    st: float,
    ed: float,
    shot_idx: int,
    *,
    motion_boost: str = "standard",
) -> dict[str, Any]:
    """为带媒体片段的镜头生成 `framed_media_callout` 舞台数据（契约 C-4 / X2 media_sandwich）。"""
    clean_said = said.strip() or Path(m_item["rel"]).stem
    short_title = clean_said[:16]
    is_own = m_item["source"] == "own"
    dur = max(0.6, ed - st)
    boost = str(motion_boost or "standard").strip().lower()

    # 按来源与画幅决定推荐变体：自有素材(framed_left) -> outer_editorial，其余 -> pills_inside
    if is_own and not (m_item["height"] > m_item["width"] > 0):
        variant = "outer_editorial"
    else:
        variant = "pills_inside"

    pills = [
        {"text": Path(m_item["rel"]).stem[:10], "at": round(st + min(0.35, dur * 0.15), 2)},
        {"text": "实测画面" if is_own else "核心证据", "at": round(st + min(1.0, dur * 0.42), 2)},
    ]
    if boost in ("engaging", "high") and dur >= 2.4:
        pills.append({"text": short_title[:8] or "重点看这里", "at": round(st + min(1.75, dur * 0.68), 2)})

    data: dict[str, Any] = {
        "clip_id": clip_obj["id"],
        "frame_box": None,
        "variant": variant,
        "pills": pills,
        "outer": {
            "side": "right",
            "eyebrow": f"SHOT {shot_idx:02d} · 实证",
            "title_parts": [{"t": short_title[:8]}, {"t": short_title[8:] or "关键事实", "accent": True}],
            "chips": ["原始实录" if is_own else "实证素材", "画框超采样"],
            "callout": {
                "label": "核心看点",
                "quote": clean_said[:28],
                "accent": [],
                "at": round(st + min(1.2, dur * 0.45), 2),
            },
        },
        "chapter_tag": f"{shot_idx:02d} 实证",
        "source_note": f"来源：{Path(m_item['rel']).stem}",
    }
    if boost in ("engaging", "high"):
        # 在真实素材画框上叠加动态圈选/指向标注，既保三层混合制又明显增强注意力引导
        data["annotations"] = [
            {
                "kind": "circle" if shot_idx % 2 == 1 else "arrow",
                "target": [0.56, 0.44],
                "label": "核心焦点",
                "at": round(st + min(0.85, dur * 0.35), 2),
            }
        ]
    return data


def generate_storyboard_scaffold(
    project_dir: str | Path,
    *,
    aesthetic: str = "saas_violet",
    aspect: str = "16:9",
    pacing: str = "curated",
    editing_style: str | None = None,
    single_polarity: bool = False,
    brand: str = "",
    no_presenter: bool = False,
    overwrite: bool = False,
    usage_ledger_path: str | Path | None = None,
    record_usage: bool = True,
    motion_boost: str = "standard",
    profile: str | None = None,
) -> dict[str, Any]:
    """一键生成合规三层混合制 `storyboard.json` 底稿（全量 64 套平等选角 + 支持个人指纹/自定义风格/注意力动效增强）。"""
    proj = Path(project_dir).resolve()
    sb_path = proj / "storyboard.json"
    if sb_path.is_file() and not overwrite:
        raise FileExistsError(f"{sb_path} 已存在；如需重新生成底稿，请加 --overwrite。")

    prof_obj: dict[str, Any] | None = None
    from .visual_library import (
        load_active_creator_profile,
        load_creator_profile,
        select_motion_prompts_for_scene,
    )

    if isinstance(profile, str):
        p_str = profile.strip()
        if p_str.lower() == "auto":
            prof_obj = load_active_creator_profile()
        elif p_str and p_str.lower() not in ("none", "off"):
            prof_obj = load_creator_profile(p_str)
    elif profile is None:
        prof_obj = load_active_creator_profile()

    eff_aesthetic = aesthetic
    if prof_obj and aesthetic == "saas_violet" and prof_obj.get("base_aesthetic"):
        eff_aesthetic = str(prof_obj["base_aesthetic"])
    eff_brand = brand or (str(prof_obj.get("brand") or "") if prof_obj else "")
    norm_edit_style = str(editing_style or (prof_obj.get("editing_style") if prof_obj else "") or "").strip().lower() or None
    eff_motion_boost = str(
        motion_boost if motion_boost != "standard" else ((prof_obj or {}).get("motion_boost") or "standard")
    ).strip().lower()
    if eff_motion_boost not in ("standard", "engaging", "high"):
        eff_motion_boost = "standard"

    from .themes import get_theme as _get_resolved_theme, resolve_stage_theme_binding

    resolved_theme_obj = _get_resolved_theme(eff_aesthetic)
    resolved_base_aes, custom_theme_ov = resolve_stage_theme_binding(eff_aesthetic)
    aesthetic = resolved_base_aes
    sig_moves = list((prof_obj or {}).get("signature_moves") or [])
    used_motion_prompt_ids: list[str] = []
    valid_transitions = {"radial_wipe", "curtain_up", "shared_morph", "camera_pan", "fade"}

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

    meta_probe = {"aspect": aspect}
    cw, ch, is_portrait = resolve_canvas_size(meta_probe)

    raw_slots: list[dict[str, Any]] = []
    if match_path.is_file():
        mdata = json.loads(match_path.read_text(encoding="utf-8"))
        raw_slots = mdata.get("slots") or []
    elif subtitles:
        raw_slots = analyze_content_slots(
            subtitles,
            pacing=pacing,
            aspect=aspect,
            project_name=proj.name,
            usage_ledger_path=usage_ledger_path,
        )

    slots = _normalize_slot_windows(raw_slots, duration)
    for sl in slots:
        if not str(sl.get("text") or "").strip() and subtitles:
            sl["text"] = _said_in_span(subtitles, sl["start"], sl["end"])

    global_text = " ".join(str(sl.get("text") or "") for sl in slots)
    cross_usage = load_primitive_usage_history(
        ledger_path=usage_ledger_path,
        exclude_project=proj.name,
    )

    recipe_id, recipe = _resolve_recipe_for_aesthetic(aesthetic, proj.name)
    polarity_plan = _build_polarity_plan(
        slots,
        duration,
        start_polarity=recipe["start_polarity"],
        single_polarity=single_polarity,
    )

    media_pool = _discover_project_media(proj)

    n = len(slots)
    person_kfs: list[dict[str, Any]] = []
    media_clips: list[dict[str, Any]] = []
    scenes: list[dict[str, Any]] = []
    used_media_rels: set[str] = set()
    tpl_counts: dict[str, int] = {}
    high_energy_used = 0

    available_videos = [m for m in media_pool if m["media_type"] == "video"]
    available_photos = [m for m in media_pool if m["media_type"] in ("photo", "receipt")]

    mid_indices = list(range(1, max(1, n - 1))) if n >= 3 else list(range(n))
    media_slot_map: dict[int, dict[str, Any]] = {}
    vid_cursor = 0
    photo_cursor = 0

    # 尽量交替分配真实素材与纯动效镜头，避免连续相邻 framed_media_callout 扎堆
    non_adj_order = mid_indices[::2] + mid_indices[1::2]
    for rank, slot_idx in enumerate(non_adj_order):
        if vid_cursor < len(available_videos):
            media_slot_map[slot_idx] = available_videos[vid_cursor]
            vid_cursor += 1
        elif photo_cursor < len(available_photos):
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
            # 若已有足够非相邻实拍位，且当前位置会紧邻上一个媒体位，则跳过保持节奏呼吸
            if (slot_idx - 1 in media_slot_map or slot_idx + 1 in media_slot_map) and len(media_slot_map) >= 2:
                continue
            media_slot_map[slot_idx] = cand_p
            photo_cursor += 1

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
    prev_polarity = ""

    for idx, sl in enumerate(slots):
        st = float(sl["start"])
        ed = float(sl["end"])
        dur_sc = max(0.5, ed - st)
        said = str(sl.get("text") or "").strip()
        m_item = media_slot_map.get(idx)
        cur_polarity = _polarity_at(polarity_plan, (st + ed) * 0.5)
        polarity_flipped = bool(prev_polarity and cur_polarity != prev_polarity)

        # 1. 人像机位规划
        if no_presenter:
            p_mode = "hidden"
        elif idx == 0 or idx == n - 1:
            p_mode = "full"
        elif m_item is not None:
            p_mode = "hidden"
        elif idx % 3 == 2:
            p_mode = "full"
        elif idx % 2 == 1:
            p_mode = "panel" if not is_portrait else "hidden"
        else:
            p_mode = "hidden"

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

        if p_mode == "full" and dur_sc >= 3.2 and not no_presenter:
            pz_t = round(st + dur_sc * 0.55, 2)
            if pz_t - st >= 0.9 and ed - pz_t >= 0.9:
                pz_kf = dict(person_kfs[-1], t=pz_t, zoom=1.13)
                pz_kf.pop("dur", None)
                person_kfs.append(pz_kf)

        # 2. 若本镜分配真实素材：按剪辑导演风格决定“高清实拍裸全屏”还是“自适应画框 + 夹心标注”
        if m_item is not None:
            is_own = m_item["source"] == "own"
            is_vid = m_item["media_type"] == "video"
            src_w = int(m_item.get("width") or 0)
            src_h = int(m_item.get("height") or 0)
            is_native_hd_vid = is_vid and (
                (src_w >= 1080 and src_h >= 1600) if is_portrait else (src_w >= 1920 and src_h >= 1080)
            )
            prefer_raw_fullbleed = is_native_hd_vid and norm_edit_style in ("hetongxue", "mediastorm")
            clip_id = f"clip_{idx + 1:02d}_{Path(m_item['rel']).stem[:20]}"
            clip_obj: dict[str, Any] = {
                "id": clip_id,
                "src": m_item["rel"],
                "media_type": m_item["media_type"],
                "source": m_item["source"],
                "layout": "full" if prefer_raw_fullbleed else "auto",
                "frame": "none" if prefer_raw_fullbleed else "auto",
                "start": round(st, 2),
                "end": round(ed, 2),
                "enter": {"kind": "fade" if prefer_raw_fullbleed else "spring_up", "dur_ms": 180 if prefer_raw_fullbleed else 380},
                "exit": {"kind": "fade", "dur_ms": 180 if prefer_raw_fullbleed else 200},
                "src_width": src_w,
                "src_height": src_h,
            }
            if prefer_raw_fullbleed:
                clip_obj["allow_fullbleed"] = True
                clip_obj["keep_topbar"] = False
            if is_vid:
                clip_obj["trim_start"] = float(m_item.get("_trim_start", 0.0))
                clip_obj["loop"] = bool(m_item["duration"] > 0 and m_item["duration"] < dur_sc)
            else:
                # B-3 修复：使用 media.py 真正消费的 rate_per_sec / focus 键名
                clip_obj["ken_burns"] = {"rate_per_sec": DEFAULT_FRAMED_KB_RATE, "focus": [0.5, 0.45]}
            if is_own and not prefer_raw_fullbleed:
                clip_obj["crop_pct"] = [0.08, 0.045, 0.0, 0.0]
                clip_obj["window_title"] = Path(m_item["rel"]).stem
                clip_obj["status_badge"] = "LIVE · 实机实录"
            media_clips.append(clip_obj)
            used_media_rels.add(m_item["rel"])

            if prefer_raw_fullbleed:
                # 剪辑风格（hetongxue/mediastorm）原生高清实拍直出全屏，不硬塞卡片画框干扰画面
                prev_polarity = cur_polarity
                continue

            # 非裸全屏媒体：生成 media_sandwich 夹心镜头（framed_media_callout）并接入 264 词典运镜/转场建议
            mp_media = select_motion_prompts_for_scene(
                "framed_media_callout",
                said,
                polarity_flipped=polarity_flipped,
                signature_moves=sig_moves,
                has_media=True,
                limit=2,
            )
            if not is_vid and mp_media.get("recommended_kb_rate"):
                clip_obj["ken_burns"]["rate_per_sec"] = round(min(0.018, max(0.006, float(mp_media["recommended_kb_rate"]))), 4)
            for mp_it in mp_media.get("motion_prompts") or []:
                if mp_it["id"] not in used_motion_prompt_ids:
                    used_motion_prompt_ids.append(mp_it["id"])

            callout_data = _build_framed_callout_data(
                clip_obj,
                m_item,
                said,
                st,
                ed,
                idx + 1,
                motion_boost=eff_motion_boost,
            )
            sc_media: dict[str, Any] = {
                "start": round(st, 2),
                "end": round(ed, 2),
                "theme": cur_polarity,
                "layer": "media_sandwich",
                "template": "framed_media_callout",
                "why": "带真实素材的自适应画框标注，保留画面清晰度与动效注意力引导",
                "motion_prompts": mp_media.get("motion_prompts") or [],
                "data": callout_data,
            }
            if polarity_flipped or (eff_motion_boost == "high" and idx > 0 and idx % 2 == 1):
                tr_kind = mp_media.get("recommended_transition")
                if tr_kind not in valid_transitions:
                    tr_kind = recipe["mutated_transition"]
                sc_media["enter_transition"] = {
                    "kind": tr_kind,
                    "origin": [0.5, 0.5],
                    "dur_ms": 380,
                    "from_scene": "auto",
                }
            scenes.append(sc_media)
            tpl_counts["framed_media_callout"] = tpl_counts.get("framed_media_callout", 0) + 1
            prev_polarity = cur_polarity
            continue

        # 3. 纯舞台镜头：全量 64 套平等选角，按句意/题材/画幅/能量配额/跨片新鲜度综合打分
        last_scene_tpl = scenes[-1]["template"] if scenes else ""
        tpl, sel_why, sel_alts, sel_energy = _choose_template_by_casting(
            sl,
            idx,
            n,
            duration=dur_sc,
            aspect=aspect,
            global_text=global_text,
            prev_tpl=last_scene_tpl,
            tpl_counts=tpl_counts,
            high_energy_used=high_energy_used,
            cross_project_usage=cross_usage,
            proj_name=proj.name,
            motion_boost=eff_motion_boost,
        )
        tpl_counts[tpl] = tpl_counts.get(tpl, 0) + 1
        if sel_energy == "high":
            high_energy_used += 1

        sc_schema = get_template_schema(tpl) or {}
        rec_theme = str(sc_schema.get("recommended_theme") or "")
        theme = "split" if rec_theme == "split" else cur_polarity
        layout_right = (not is_portrait) and (p_mode == "panel")

        seed_data = build_template_seed_data(
            tpl,
            said=said,
            start=st,
            end=ed,
            layout_right=layout_right,
            image_path=None,
            shot_idx=idx + 1,
        )
        mp_scene = select_motion_prompts_for_scene(
            tpl,
            said,
            polarity_flipped=polarity_flipped,
            signature_moves=sig_moves,
            has_media=False,
            limit=2,
        )
        for mp_it in mp_scene.get("motion_prompts") or []:
            if mp_it["id"] not in used_motion_prompt_ids:
                used_motion_prompt_ids.append(mp_it["id"])
        if tpl == "kinetic_stamp_pop" and mp_scene.get("recommended_variant") in ("stamp", "rise", "blur_focus", "mask_up"):
            seed_data["variant"] = mp_scene["recommended_variant"]

        cam_motion = "settle_push" if idx == 0 else ("push_in" if idx % 2 == 1 else "pull_out")
        scene_entry: dict[str, Any] = {
            "start": round(st, 2),
            "end": round(ed, 2),
            "theme": theme,
            "template": tpl,
            "camera_motion": cam_motion,
            "why": sel_why,
            "alternatives": sel_alts,
            "motion_prompts": mp_scene.get("motion_prompts") or [],
            "data": seed_data,
        }
        if polarity_flipped:
            tr_kind = mp_scene.get("recommended_transition")
            if tr_kind not in valid_transitions:
                tr_kind = recipe["mutated_transition"]
            scene_entry["enter_transition"] = {
                "kind": tr_kind,
                "origin": [0.82, 0.14],
                "dur_ms": 400,
                "from_scene": "auto",
            }
        if tpl == "ar_spatial_orbit_3d" and not no_presenter:
            scene_entry["layer"] = "ar_sandwich"
            if not seed_data.get("images") and available_photos:
                seed_data["images"] = [p["rel"] for p in available_photos[:6]]
            for k_i in range(len(person_kfs) - 1, -1, -1):
                if abs(float(person_kfs[k_i].get("t", -1.0)) - round(st, 2)) < 0.08:
                    person_kfs[k_i] = {"t": round(st, 2), "mode": "full", "zoom": 1.0, "dur": 0.01 if idx == 0 else 0.22}
                    break
        scenes.append(scene_entry)
        prev_polarity = cur_polarity

    # 4. 章节导航条（按全片切 3-5 段）
    chap_count = min(max(3, n // 2), 5)
    chap_step = max(1, n // chap_count)
    chapters = [
        {"name": f"{ci + 1:02d} 段落{ci + 1}", "start": round(float(slots[min(ci * chap_step, n - 1)]["start"]), 2)}
        for ci in range(chap_count)
    ]

    # 5. BGM 分段：吸附章节边界（彻底告别 duration * 0.58 机械切分），保留合法 volume 键
    st_a, st_b = recipe["bgm_pair"]
    if duration >= 28.0 and len(chapters) >= 2:
        mid_ch = chapters[len(chapters) // 2]
        split_t = round(float(mid_ch["start"]), 2)
        if 4.0 < split_t < duration - 4.0:
            bgm_segments = [
                {"start": 0.0, "end": split_t, "style": st_a, "volume": 0.125, "section_energy": "body"},
                {"start": split_t, "end": round(duration, 2), "style": st_b, "volume": 0.135, "section_energy": "climax"},
            ]
        else:
            bgm_segments = [{"start": 0.0, "end": round(duration, 2), "style": st_a, "volume": 0.125, "section_energy": "body"}]
    else:
        bgm_segments = [{"start": 0.0, "end": round(duration, 2), "style": st_a, "volume": 0.125, "section_energy": "body"}]

    # 6. SFX：不再使用盲目 _SFX_ROTATION / +0.08s / volume，交由 Track D 配方引擎按契约 X5 自动推导
    sfx_cues: list[dict[str, Any]] = []

    # 7. 待审片 visual_reviews 占位
    visual_reviews = {
        rel: {
            "score": 0,
            "note": "待审片：查看 output/assets_sheet.jpg 后填写真实 1-5 分与画面评语",
        }
        for rel in sorted(used_media_rels)
    }

    sub_default = "capsule_dark"
    try:
        from .themes import get_theme  # type: ignore[import-not-found]

        sub_default = str(get_theme(aesthetic).get("subtitle") or "capsule_dark")
    except Exception:
        pass

    merged_ov: dict[str, Any] = {
        "motion_feel": recipe["mutated_motion_feel"],
        "surface": recipe["mutated_surface"],
    }
    if custom_theme_ov:
        merged_ov.update(custom_theme_ov)

    meta_dict: dict[str, Any] = {
        "title": f"{proj.name} · 精剪底稿（待导演精修文案）",
        "aspect": aspect,
        "brand": eff_brand or proj.name.upper(),
        "status_pill": "实测 · 精讲",
        "aesthetic": aesthetic,
        "recipe_ref": recipe_id,
        "theme_overrides": merged_ov,
        "polarity_plan": polarity_plan,
        "subtitle": {"style": sub_default, "accent_words": []},
        "subtitle_style": sub_default,
        "pacing": pacing,
        "motion_boost": eff_motion_boost,
        "width": cw,
        "height": ch,
        "fps": 30,
        "no_presenter": bool(no_presenter),
        "audio": {
            "sfx_mode": "auto",
            "master_profile": recipe["master_profile"],
        },
        "visual_reviews": visual_reviews,
        "_needs_polish": True,
        "_polish_checklist": [
            "1. 查看 output/assets_sheet.jpg，逐条将 visual_reviews 中的 score(1-5) 与 note 替换为真实审片结果",
            "2. 按各镜口播核心观点精炼 scenes[].data 标题/数字/对比项与 chapters 名称（杜绝照抄整句字幕）",
            "3. 核对字幕错别字写入 subtitle_overrides，完成后删除 _needs_polish 与 _polish_checklist",
        ],
    }
    if eff_aesthetic != aesthetic:
        meta_dict["style_id"] = eff_aesthetic
    style_origin = str(resolved_theme_obj.get("origin") or ("builtin" if eff_aesthetic == aesthetic else "custom"))
    meta_dict["visual_library_used"] = {
        "style_id": eff_aesthetic,
        "base_aesthetic": aesthetic,
        "style_origin": style_origin,
        "film_history_id": resolved_theme_obj.get("film_history_id") or "",
        "film_history_prompt_zh": resolved_theme_obj.get("film_history_prompt_zh") or "",
        "profile_id": prof_obj["id"] if prof_obj else "",
        "motion_prompt_ids": used_motion_prompt_ids,
    }
    if norm_edit_style:
        meta_dict["editing_style"] = norm_edit_style
    if single_polarity:
        meta_dict["single_polarity"] = True
    if prof_obj:
        from .visual_library import apply_profile_to_meta

        meta_dict = apply_profile_to_meta(meta_dict, prof_obj)

    storyboard: dict[str, Any] = {
        "meta": meta_dict,
        "audio": {
            "voice_denoise": "auto",
            "bgm_volume": 0.13,
            "sfx_volume": 0.21,
            "sfx_policy": pacing,
            "sfx_mode": "auto",
            "master_profile": recipe["master_profile"],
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

    # 登记到跨片防撞脸账本（临时目录跑单测时不污染仓库默认账本，显式传入 usage_ledger_path 时照常写入）
    non_media_tpls = [
        str(s["template"])
        for s in scenes
        if s.get("template") and s.get("template") != "framed_media_callout"
    ]
    is_temp_proj = False
    try:
        proj.relative_to(Path(tempfile.gettempdir()).resolve())
        is_temp_proj = True
    except ValueError:
        is_temp_proj = False
    if record_usage and non_media_tpls and (usage_ledger_path is not None or not is_temp_proj):
        try:
            record_project_primitives(
                proj.name,
                non_media_tpls,
                ledger_path=usage_ledger_path,
                aesthetic=aesthetic,
                editing_style=norm_edit_style or "",
                aspect=aspect,
            )
        except Exception:
            pass

    distinct_tpls = sorted({s["template"] for s in scenes})
    return {
        "storyboard_path": str(sb_path),
        "project": proj.name,
        "duration": round(duration, 2),
        "aspect": aspect,
        "aesthetic": eff_aesthetic,
        "base_aesthetic": aesthetic,
        "style_origin": style_origin,
        "editing_style": norm_edit_style,
        "motion_boost": eff_motion_boost,
        "profile": prof_obj["id"] if prof_obj else None,
        "motion_prompts_used": used_motion_prompt_ids,
        "recipe_ref": recipe_id,
        "polarity_flips": max(0, len(polarity_plan) - 1),
        "pacing": pacing,
        "scenes_count": len(scenes),
        "media_clips_count": len(media_clips),
        "person_keyframes_count": len(person_kfs),
        "sfx_cues_count": len(sfx_cues),
        "distinct_templates": distinct_tpls,
        "needs_review_assets": sorted(used_media_rels),
    }
