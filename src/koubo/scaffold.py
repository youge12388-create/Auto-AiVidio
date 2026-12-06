"""五轴可组合语法分镜骨架生成器（Storyboard Scaffold，Blueprint §3.3 B-3）。

目标：把机械性的时间轴切分、三层混合制配比、分辨率感知自适应画框（`layout:"auto"`）、
叙事极性翻转规划（`polarity_plan`）、视觉句式加权选型 + 项目名种子 1–2 轴变异（防模板锁死）、
SHA-256 素材防复用分配、人像机位节奏与章节吸附 BGM 一次性由确定性 Python 生成为合法的
`storyboard.json` 底稿，并保留 `meta._needs_polish = true` 与待审片 `visual_reviews` 门禁。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from PIL import Image

from .config import resolve_canvas_size
from .matcher import analyze_content_slots
from .media import DEFAULT_FRAMED_KB_RATE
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
        "themes": ["porcelain_jade", "warm_studio"],
        "start_polarity": "light",
        "frame_pref": "browser",
        "motion_feel": "playful",
        "transition": "radial_wipe",
        "master_profile": "viral_explainer",
        "bgm_pair": ("tech_groove", "business_pulse"),
    },
    "story_cinema": {
        "themes": ["cinema_atelier", "archival_paper"],
        "start_polarity": "dark",
        "frame_pref": "mat",
        "motion_feel": "cinematic",
        "transition": "fade",
        "master_profile": "editorial_cinema",
        "bgm_pair": ("warm_story", "cinematic_epic"),
    },
}

# 按视觉句式（钩子 / 证据 / 对比 / 结构 / 数据 / 金句）组织的原语候选池（不再写死首尾固定模板）
_ROLE_PRIMITIVE_POOLS: dict[str, list[str]] = {
    "hook": [
        "kinetic_stamp_pop",
        "parallax_wall_hero",
        "atelier_title_plate",
        "floating_wing_badges",
        "shader_tyndall_reveal",
    ],
    "evidence": [
        "framed_media_callout",
        "vision_curved_terminal_3d",
        "editorial_stat_sheet",
        "saas_window_stage",
    ],
    "compare": [
        "card_flip_reveal",
        "asymmetric_focus_morph",
        "saas_compare_flow",
        "myth_buster",
    ],
    "structure": [
        "card_stack_3d",
        "timeline_graph_flow",
        "bento_glass_stack_3d",
        "pipeline",
    ],
    "data": [
        "prism_metric_monolith_3d",
        "saas_hero_metric",
        "cinema_stage_chart",
        "editorial_stat_sheet",
    ],
    "verdict": [
        "kinetic_stamp_pop",
        "stamp_verdict_seal",
        "saas_receipt_verdict",
        "atelier_title_plate",
    ],
}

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
) -> list[dict[str, Any]]:
    """按叙事节拍规划全片明暗翻转（>=45s 至少 1 次翻转，>=100s 至少 2 次翻转；告别 idx % 3）。"""
    n = len(slots)
    first_pol = "light" if str(start_polarity).lower() == "light" else "dark"
    other_pol = "dark" if first_pol == "light" else "light"

    if duration >= 100.0 and n >= 4:
        # 4 幕（3 次翻转）：钩子 -> 痛点 -> 干货 -> 收尾
        cuts = [0, max(1, n // 4), max(2, n // 2), max(3, (3 * n) // 4), n]
        pols = [first_pol, other_pol, first_pol, other_pol]
    elif duration >= 45.0 and n >= 3:
        # 3 幕（2 次翻转）：钩子/立论 -> 拆解 -> 收尾
        cuts = [0, max(1, n // 3), max(2, (2 * n) // 3), n]
        pols = [first_pol, other_pol, first_pol]
    elif duration >= 18.0 and n >= 2:
        # 2 幕（1 次翻转）：开场 -> 主体展开
        cuts = [0, max(1, n // 2), n]
        pols = [first_pol, other_pol]
    else:
        return [{"start": 0.0, "end": round(duration, 2), "polarity": first_pol}]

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


def _infer_visual_role(slot: dict[str, Any], idx: int, total: int) -> str:
    """根据位置与口播语义簇映射视觉句式角色。"""
    if idx == 0:
        return "hook"
    if idx == total - 1 and total >= 3:
        return "verdict"
    cluster = str(slot.get("cluster") or "").strip().lower()
    said = str(slot.get("text") or "")
    if any(k in cluster for k in ("compare", "contrast", "myth", "vs")) or any(
        w in said for w in ("对比", "传统", "区别", "相反", "而是", "误区")
    ):
        return "compare"
    if any(k in cluster for k in ("metric", "number", "data", "stat", "kpi")) or any(
        w in said for w in ("倍", "%", "万", "亿", "数据", "提升", "成本")
    ):
        return "data"
    if any(k in cluster for k in ("step", "flow", "pipeline", "timeline", "arch")) or any(
        w in said for w in ("步骤", "三步", "流程", "链路", "架构", "历史", "阶段")
    ):
        return "structure"
    if idx % 2 == 1:
        return "structure"
    return "data"


def _choose_template_by_grammar(
    slot: dict[str, Any],
    idx: int,
    total: int,
    prev_tpl: str,
    tpl_counts: dict[str, int],
    distinct_used: list[str],
    proj_name: str,
    is_short: bool,
) -> str:
    """按视觉句式加权选型，遵守相邻不重复、单一原语占比 <=30% 与短片 <=6 套原语收束。"""
    role = _infer_visual_role(slot, idx, total)
    candidates = list(_ROLE_PRIMITIVE_POOLS.get(role, _ROLE_PRIMITIVE_POOLS["structure"]))

    # 若语义匹配器给了推荐模板且已注册，前置加权
    rec = str(((slot.get("recommended_effect") or {}).get("template")) or "").strip()
    if rec and get_template_schema(rec) and rec not in candidates:
        candidates.insert(1, rec)

    # 过滤掉未在 schema 注册的模板（兼容阶段防御），并按项目名种子做偏移防锁死
    valid_cands = [t for t in candidates if get_template_schema(t) or t in _ROLE_PRIMITIVE_POOLS["hook"] or t in (
        "kinetic_stamp_pop",
        "card_stack_3d",
        "card_flip_reveal",
        "framed_media_callout",
        "parallax_wall_hero",
        "timeline_graph_flow",
        "asymmetric_focus_morph",
    )]
    if not valid_cands:
        valid_cands = ["kinetic_stamp_pop", "card_stack_3d", "saas_hero_metric"]

    rot = _seed_int(proj_name, f"slot_{idx}_{role}") % len(valid_cands)
    ordered = valid_cands[rot:] + valid_cands[:rot]

    # 单一原语占比 <= 30%（至少允许 1 次，n>=4 时 ceil(n*0.30) 或 floor）
    max_per_tpl = max(1, int(total * 0.30)) if total >= 4 else max(1, total - 1)
    # 短片保持总独立模板 <= 6（含可能的 framed_media_callout，留 1 个余量）
    short_cap = 5

    # 优先选满足不重复 + 不超 30% + 不超短片上限的模板
    for cand in ordered:
        if cand == prev_tpl:
            continue
        if tpl_counts.get(cand, 0) >= max_per_tpl:
            continue
        if is_short and (cand not in distinct_used) and len(distinct_used) >= short_cap:
            continue
        return cand

    # 若短片已达上限，从已用池中挑非相邻且未超占比的
    for cand in distinct_used:
        if cand != prev_tpl and tpl_counts.get(cand, 0) < max_per_tpl:
            return cand

    for cand in ordered:
        if cand != prev_tpl:
            return cand
    return ordered[0]


def _build_framed_callout_data(
    clip_obj: dict[str, Any],
    m_item: dict[str, Any],
    said: str,
    st: float,
    ed: float,
    shot_idx: int,
) -> dict[str, Any]:
    """为带媒体片段的镜头生成 `framed_media_callout` 舞台数据（契约 C-4 / X2 media_sandwich）。"""
    clean_said = said.strip() or Path(m_item["rel"]).stem
    short_title = clean_said[:16]
    is_own = m_item["source"] == "own"
    dur = max(0.6, ed - st)

    # 按来源与画幅决定推荐变体：自有素材(framed_left) -> outer_editorial，其余 -> pills_inside
    if is_own and not (m_item["height"] > m_item["width"] > 0):
        variant = "outer_editorial"
    else:
        variant = "pills_inside"

    pills = [
        {"text": Path(m_item["rel"]).stem[:10], "at": round(st + min(0.35, dur * 0.15), 2)},
        {"text": "实测画面" if is_own else "核心证据", "at": round(st + min(1.0, dur * 0.42), 2)},
    ]
    return {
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
    """一键生成合规五轴语法三层混合制 `storyboard.json` 底稿（带 `_needs_polish` 质量门禁）。"""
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

    recipe_id, recipe = _resolve_recipe_for_aesthetic(aesthetic, proj.name)
    polarity_plan = _build_polarity_plan(slots, duration, start_polarity=recipe["start_polarity"])

    media_pool = _discover_project_media(proj)

    n = len(slots)
    person_kfs: list[dict[str, Any]] = []
    media_clips: list[dict[str, Any]] = []
    scenes: list[dict[str, Any]] = []
    used_media_rels: set[str] = set()
    tpl_counts: dict[str, int] = {}
    distinct_non_media_tpls: list[str] = []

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

        # 2. 若本镜分配真实素材，写入自适应画框 media_clips（告别写死大框），并同步生成 framed_media_callout 夹心镜头
        if m_item is not None:
            is_own = m_item["source"] == "own"
            is_vid = m_item["media_type"] == "video"
            clip_id = f"clip_{idx + 1:02d}_{Path(m_item['rel']).stem[:20]}"
            clip_obj: dict[str, Any] = {
                "id": clip_id,
                "src": m_item["rel"],
                "media_type": m_item["media_type"],
                "source": m_item["source"],
                "layout": "auto",
                "frame": "auto",
                "start": round(st, 2),
                "end": round(ed, 2),
                "enter": {"kind": "spring_up", "dur_ms": 380},
                "exit": {"kind": "fade", "dur_ms": 200},
                "src_width": int(m_item.get("width") or 0),
                "src_height": int(m_item.get("height") or 0),
            }
            if is_vid:
                clip_obj["trim_start"] = float(m_item.get("_trim_start", 0.0))
                clip_obj["loop"] = bool(m_item["duration"] > 0 and m_item["duration"] < dur_sc)
            else:
                # B-3 修复：使用 media.py 真正消费的 rate_per_sec / focus 键名
                clip_obj["ken_burns"] = {"rate_per_sec": DEFAULT_FRAMED_KB_RATE, "focus": [0.5, 0.45]}
            if is_own:
                clip_obj["crop_pct"] = [0.08, 0.045, 0.0, 0.0]
                clip_obj["window_title"] = Path(m_item["rel"]).stem
                clip_obj["status_badge"] = "LIVE · 实机实录"
            media_clips.append(clip_obj)
            used_media_rels.add(m_item["rel"])

            # B-3：有媒体时不再跳过舞台文字，改为生成 media_sandwich 夹心镜头（framed_media_callout）
            callout_data = _build_framed_callout_data(clip_obj, m_item, said, st, ed, idx + 1)
            sc_media: dict[str, Any] = {
                "start": round(st, 2),
                "end": round(ed, 2),
                "theme": cur_polarity,
                "layer": "media_sandwich",
                "template": "framed_media_callout",
                "data": callout_data,
            }
            if polarity_flipped:
                sc_media["enter_transition"] = {
                    "kind": recipe["mutated_transition"],
                    "origin": [0.5, 0.5],
                    "dur_ms": 400,
                    "from_scene": "auto",
                }
            scenes.append(sc_media)
            tpl_counts["framed_media_callout"] = tpl_counts.get("framed_media_callout", 0) + 1
            prev_polarity = cur_polarity
            continue

        # 3. 纯舞台镜头：按视觉句式加权选择，遵守防锁死与多样性约束
        last_scene_tpl = scenes[-1]["template"] if scenes else ""
        tpl = _choose_template_by_grammar(
            sl,
            idx,
            n,
            last_scene_tpl,
            tpl_counts,
            distinct_non_media_tpls,
            proj.name,
            is_short=is_short,
        )
        tpl_counts[tpl] = tpl_counts.get(tpl, 0) + 1
        if tpl not in distinct_non_media_tpls:
            distinct_non_media_tpls.append(tpl)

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
        scene_entry: dict[str, Any] = {
            "start": round(st, 2),
            "end": round(ed, 2),
            "theme": theme,
            "template": tpl,
            "data": seed_data,
        }
        if polarity_flipped:
            scene_entry["enter_transition"] = {
                "kind": recipe["mutated_transition"],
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

    storyboard: dict[str, Any] = {
        "meta": {
            "title": f"{proj.name} · 精剪底稿（待导演精修文案）",
            "aspect": aspect,
            "brand": brand or proj.name.upper(),
            "status_pill": "实测 · 精讲",
            "aesthetic": aesthetic,
            "recipe_ref": recipe_id,
            "theme_overrides": {
                "motion_feel": recipe["mutated_motion_feel"],
                "surface": recipe["mutated_surface"],
            },
            "polarity_plan": polarity_plan,
            "subtitle": {"style": sub_default, "accent_words": []},
            "subtitle_style": sub_default,
            "pacing": pacing,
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
        },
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
    distinct_tpls = sorted({s["template"] for s in scenes})
    return {
        "storyboard_path": str(sb_path),
        "project": proj.name,
        "duration": round(duration, 2),
        "aspect": aspect,
        "aesthetic": aesthetic,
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
