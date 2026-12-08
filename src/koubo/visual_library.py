"""可扩展视觉风格库、5 轴风格基因混搭裂变器、创作者个人指纹档案与双语动效/影像词典。

核心定位：
1. **私人风格库沉淀闭环**：把对标截图/视频反推配色、或基因混搭生成的自定义双极性主题
   持久化写入 ``assets/visual_library/custom_styles/<id>.json``，强制过 WCAG >= 4.5
   对比度自愈守护，全链路无缝接入 ``themes`` / ``lookdev`` / ``scaffold`` / ``vibe``；
2. **风格基因混搭裂变（Style Remix）**：将 2-5 套基础风格拆解为 5 条视觉基因
   （色板、底纹、字体、手感、圆角/字幕），自动交叉组合裂变出多套合规新风格；
3. **创作者个人指纹（Creator Fingerprint Profile）**：沉淀账号级专属主色、IP 形象、
   固定角标、字幕风格、节奏基准与注意力动效增强档位（``motion_boost``），新片一键叠加；
4. **专业词典统一检索**：整合 MIT 开源 ``showheyohtaki/motion-prompt`` 全量 264 项
   中英双语词条 + 200 年影像艺术史 48 套精选风格（并支持外部 JSON/CSV 批量导入）。
"""

from __future__ import annotations

import colorsys
import copy
import csv
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import (
    ASSETS_VISUAL_LIBRARY_DIR,
    CREATOR_PROFILES_DIR,
    CUSTOM_STYLES_DIR,
    FILM_HISTORY_STYLES_PATH,
    MOTION_PROMPT_CATALOG_PATH,
)

_SAFE_ID_RE = re.compile(r"[^a-z0-9_]+")
_HEX_RE = re.compile(r"^#?[0-9a-fA-F]{6}$")

# 将 Motion Prompt 编号直接桥接到本仓库已可执行的 3D / 2D 引擎积木，供图鉴高亮、AI 选型与分镜直连
ENGINE_BRIDGE_MAP: dict[str, dict[str, Any]] = {
    # Motion graphics -> templates/motion_grammar.js & stage.html
    "#001": {"engine": "2D+3D", "api": "KouboMotion.overshoot / kinetic_stamp_pop / VibeKit.spring", "templates": ["kinetic_stamp_pop", "floating_wing_badges", "stamp_verdict_seal"], "variant": "stamp"},
    "#002": {"engine": "2D+3D", "api": "KouboStage.motion().staggerMs / VibeKit.staggerSpring", "templates": ["bullets", "kinetic_stamp_pop", "card_stack_3d", "deck_shuffle_3d"]},
    "#003": {"engine": "2D", "api": "KouboMotion.attentionPulse / mindmap_burst / danmaku_barrage_storm", "templates": ["mindmap_burst", "danmaku_barrage_storm", "kinetic_typo_stomp"]},
    "#004": {"engine": "2D+3D", "api": "timeline_graph_flow / saas_curve_flow / VibeKit.createNodeGraph", "templates": ["timeline_graph_flow", "saas_curve_flow", "beam_hub_matrix"]},
    "#005": {"engine": "2D", "api": "kinetic_stamp_pop (variant: 'mask_up') / enter_transition: curtain_up", "templates": ["kinetic_stamp_pop", "atelier_title_plate", "title_card"], "variant": "mask_up", "enter_transition": "curtain_up"},
    "#006": {"engine": "2D", "api": "terminal_code_matrix / vision_curved_terminal_3d", "templates": ["terminal_code_matrix", "vision_curved_terminal_3d"]},
    "#007": {"engine": "2D", "api": "kinetic_stamp_pop.counter / saas_hero_metric / counter_equation / prism_metric_monolith_3d", "templates": ["saas_hero_metric", "counter_equation", "prism_metric_monolith_3d", "editorial_stat_sheet", "metrics"]},
    "#008": {"engine": "2D+3D", "api": "kinetic_stamp_pop / kinetic_hero / kinetic_typo_stomp / VibeKit.createKineticText", "templates": ["kinetic_stamp_pop", "kinetic_hero", "kinetic_typo_stomp", "person_callout"]},
    "#009": {"engine": "2D+3D", "api": "KouboStage.evalEase / VibeKit.easeOutCubic", "templates": ["framed_media_callout", "saas_window_stage"]},
    "#010": {"engine": "2D+3D", "api": "KouboMotion.overshoot / stamp_verdict_seal / VibeKit.easeOutBack", "templates": ["stamp_verdict_seal", "myth_buster", "sticker_relay_handoff"]},
    "#011": {"engine": "2D", "api": "KouboMotion.squashStretch / sticker_relay_handoff", "templates": ["sticker_relay_handoff", "kinetic_typo_stomp"]},
    "#012": {"engine": "2D", "api": "asymmetric_focus_morph / enter_transition: shared_morph", "templates": ["asymmetric_focus_morph", "saas_compare_flow"], "enter_transition": "shared_morph"},
    "#013": {"engine": "3D", "api": "VibeKit.createLiquidCardTexture"},
    "#015": {"engine": "2D", "api": "particle_converge / scroll_converge", "templates": ["particle_converge", "scroll_converge"]},
    "#016": {"engine": "2D", "api": "parallax_wall_hero / masonry_media_collage", "templates": ["parallax_wall_hero", "masonry_media_collage"]},
    "#017": {"engine": "2D", "api": "enter_transition: radial_wipe / curtain_up", "enter_transition": "radial_wipe"},
    "#020": {"engine": "2D+3D", "api": "enter_transition: radial_wipe / stage_wall_3d", "templates": ["stage_wall_3d", "ar_spatial_orbit_3d"], "enter_transition": "radial_wipe"},
    "#021": {"engine": "2D+3D", "api": "card_flip_reveal / deck_shuffle_3d / VibeKit.createFlipCardMesh", "templates": ["card_flip_reveal", "deck_shuffle_3d"]},
    "#022": {"engine": "2D", "api": "shader_tyndall_reveal / spotlight_x_ray", "templates": ["shader_tyndall_reveal", "spotlight_x_ray"]},
    "#023": {"engine": "2D", "api": "glitch_cyber_alert", "templates": ["glitch_cyber_alert"]},
    "#024": {"engine": "2D", "api": "stamp_verdict_seal / kinetic_typo_stomp / myth_buster", "templates": ["stamp_verdict_seal", "kinetic_typo_stomp", "myth_buster"]},
    "#043": {"engine": "2D+3D", "api": "enter_transition: camera_pan / VibeKit.applyCameraMove(cam, 'whip_pan', u)", "enter_transition": "camera_pan"},
    "#044": {"engine": "2D", "api": "enter_transition: fade", "enter_transition": "fade"},
    "#045": {"engine": "2D", "api": "before_after_wipe / enter_transition: curtain_up", "templates": ["before_after_wipe"], "enter_transition": "curtain_up"},
    "#058": {"engine": "2D", "api": "spatial_carousel_deck_3d / orbit_3d_ring", "templates": ["spatial_carousel_deck_3d", "orbit_3d_ring"]},
    "#068": {"engine": "2D", "api": "pipeline / timeline_evolution / saas_curve_flow", "templates": ["pipeline", "timeline_evolution", "saas_curve_flow"]},
    "#080": {"engine": "2D", "api": "highlighter_doc_extract / framed_media_callout(annotations)", "templates": ["highlighter_doc_extract", "framed_media_callout"]},
    "#083": {"engine": "2D", "api": "browser_agent / saas_sidebar_showcase", "templates": ["browser_agent", "saas_sidebar_showcase"]},
    "#087": {"engine": "2D", "api": "before_after_wipe / compare / paper_balance_scale", "templates": ["before_after_wipe", "compare", "paper_balance_scale"]},
    "#094": {"engine": "2D", "api": "parallax_wall_hero (variant: 'marquee') / danmaku_barrage_storm", "templates": ["parallax_wall_hero", "danmaku_barrage_storm"]},
    "#121": {"engine": "2D", "api": "KouboMotion.anticipation / speed_race", "templates": ["speed_race", "bar_race_leaderboard"]},
    "#122": {"engine": "2D", "api": "KouboMotion.followThrough / paper_balance_scale", "templates": ["paper_balance_scale", "card_flip_reveal"]},
    "#123": {"engine": "2D+3D", "api": "KouboMotion.overshoot / VibeKit.spring", "templates": ["floating_wing_badges", "sticker_relay_handoff"]},
    "#125": {"engine": "2D", "api": "KouboMotion.attentionPulse / mindmap_burst / radar_to_sheet", "templates": ["mindmap_burst", "radar_to_sheet", "console_hud_telemetry"]},
    "#126": {"engine": "2D", "api": "timeline_graph_flow / beam_hub_matrix", "templates": ["timeline_graph_flow", "beam_hub_matrix"]},
    "#143": {"engine": "2D", "api": "card_stack_3d / bento_glass_stack_3d", "templates": ["card_stack_3d", "bento_glass_stack_3d"]},
    "#144": {"engine": "2D", "api": "magazine_editorial_split / split_showcase / compare", "templates": ["magazine_editorial_split", "split_showcase", "compare"]},
    "#219": {"engine": "2D", "api": "timeline_graph_flow (mode: 'tree')", "templates": ["timeline_graph_flow"]},
    "#221": {"engine": "2D", "api": "mindmap_burst", "templates": ["mindmap_burst"]},
    "#222": {"engine": "2D", "api": "pipeline / saas_curve_flow", "templates": ["pipeline", "saas_curve_flow"]},
    "#228": {"engine": "2D", "api": "radar_pentagon_chart / radar_to_sheet", "templates": ["radar_pentagon_chart", "radar_to_sheet"]},
    "#234": {"engine": "2D", "api": "timeline_evolution / timeline_graph_flow", "templates": ["timeline_evolution", "timeline_graph_flow"]},
    "#235": {"engine": "2D", "api": "funnel_conversion", "templates": ["funnel_conversion"]},
    "#239": {"engine": "2D", "api": "pipeline / bullets", "templates": ["pipeline", "bullets"]},
    # Camera moves -> vibe/vibe_kit.js applyCameraMove
    "#025": {"engine": "3D+2D", "api": "VibeKit.applyCameraMove(cam, 'pan', u) / enter_transition: camera_pan", "enter_transition": "camera_pan"},
    "#026": {"engine": "3D", "api": "VibeKit.applyCameraMove(cam, 'tilt', u)"},
    "#027": {"engine": "3D+2D", "api": "VibeKit.applyCameraMove(cam, 'dolly_in', u) / ken_burns push", "kb_rate": 0.014},
    "#028": {"engine": "3D+2D", "api": "VibeKit.applyCameraMove(cam, 'zoom_in', u) / person punch zoom", "kb_rate": 0.016},
    "#029": {"engine": "3D", "api": "VibeKit.applyCameraMove(cam, 'tracking', u)"},
    "#030": {"engine": "3D+2D", "api": "VibeKit.applyCameraMove(cam, 'orbit', u) / orbit_3d_ring", "templates": ["orbit_3d_ring", "ar_spatial_orbit_3d"]},
    "#031": {"engine": "3D", "api": "VibeKit.applyCameraMove(cam, 'crane_up', u)"},
    "#032": {"engine": "3D", "api": "VibeKit.applyCameraMove(cam, 'dolly_zoom', u)"},
    "#033": {"engine": "3D+2D", "api": "VibeKit.applyCameraMove(cam, 'rack_focus', u) / kinetic_stamp_pop (blur_focus)", "variant": "blur_focus"},
    "#034": {"engine": "3D", "api": "VibeKit.applyCameraMove(cam, 'handheld', u)"},
    "#036": {"engine": "3D", "api": "VibeKit.applyCameraMove(cam, 'dutch_angle', u)"},
    "#042": {"engine": "3D", "api": "VibeKit.applyCameraMove(cam, 'whip_pan', u)"},
    "#169": {"engine": "3D", "api": "VibeKit.applyCameraMove(cam, 'dolly_out', u)"},
    "#170": {"engine": "3D", "api": "VibeKit.applyCameraMove(cam, 'arc_push', u)"},
    # Lighting & photo -> vibe/vibe_kit.js applyLightingPreset
    "#097": {"engine": "3D", "api": "VibeKit.applyLightingPreset(studio, 'backlight')"},
    "#098": {"engine": "3D+2D", "api": "VibeKit.applyLightingPreset(studio, 'rim_neon') / console_hud_telemetry", "templates": ["console_hud_telemetry", "prism_metric_monolith_3d"]},
    "#100": {"engine": "3D", "api": "VibeKit.applyLightingPreset(studio, 'split_dramatic')"},
    "#101": {"engine": "3D", "api": "VibeKit.applyLightingPreset(studio, 'rembrandt')"},
    "#103": {"engine": "3D", "api": "VibeKit.applyLightingPreset(studio, 'golden_hour')"},
    "#104": {"engine": "3D", "api": "VibeKit.applyLightingPreset(studio, 'blue_hour')"},
    "#105": {"engine": "3D", "api": "VibeKit.applyLightingPreset(studio, 'chiaroscuro')"},
    "#106": {"engine": "3D", "api": "VibeKit.applyLightingPreset(studio, 'soft_editorial')"},
}

ACTIVE_PROFILE_FILENAME = "_active.json"


def sanitize_style_id(raw: str, prefix: str = "custom") -> str:
    """规范化风格/档案 ID 为纯小写字母数字下划线。"""
    cleaned = _SAFE_ID_RE.sub("_", str(raw or "").strip().lower()).strip("_")
    if not cleaned:
        digest = hashlib.sha256(str(raw or prefix).encode("utf-8")).hexdigest()[:8]
        cleaned = f"{prefix}_{digest}"
    if cleaned[0].isdigit():
        cleaned = f"{prefix}_{cleaned}"
    return cleaned[:48]


def _norm_hex(value: str, fallback: str = "#8554E8") -> str:
    s = str(value or "").strip()
    if not _HEX_RE.match(s):
        return fallback
    return "#" + s.lstrip("#").upper()


def _hex_to_rgb(hx: str) -> tuple[int, int, int]:
    s = _norm_hex(hx).lstrip("#")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def _rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, int(r))):02X}{max(0, min(255, int(g))):02X}{max(0, min(255, int(b))):02X}"


def _adjust_hex_for_contrast(
    fg_hex: str,
    bg_hex: str,
    *,
    polarity: str,
    min_ratio: float = 4.65,
) -> str:
    """在保持色相的前提下微调明度，确保 fg 对 bg 满足 WCAG >= min_ratio。"""
    from .themes import contrast_ratio

    fg = _norm_hex(fg_hex)
    bg = _norm_hex(bg_hex, "#FFFFFF" if polarity == "light" else "#141418")
    if contrast_ratio(fg, bg) >= min_ratio:
        return fg

    r, g, b = _hex_to_rgb(fg)
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    # 亮底往深处压，暗底往亮处提
    direction = -1.0 if polarity == "light" else 1.0
    best_hex = fg
    best_cr = contrast_ratio(fg, bg)

    for step in range(1, 46):
        nl = max(0.06, min(0.94, l + direction * step * 0.02))
        ns = max(0.18, min(0.92, s if polarity == "light" else min(s, 0.85)))
        nr, ng, nb = colorsys.hls_to_rgb(h, nl, ns)
        cand = _rgb_to_hex(round(nr * 255), round(ng * 255), round(nb * 255))
        cr = contrast_ratio(cand, bg)
        if cr > best_cr:
            best_cr = cr
            best_hex = cand
        if cr >= min_ratio:
            return cand
    return best_hex


def _derive_accent_2(accent_hex: str, polarity: str) -> str:
    r, g, b = _hex_to_rgb(accent_hex)
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    nl = max(0.12, min(0.88, l - 0.09 if polarity == "light" else l - 0.14))
    nr, ng, nb = colorsys.hls_to_rgb(h, nl, min(0.95, s * 1.05))
    return _rgb_to_hex(round(nr * 255), round(ng * 255), round(nb * 255))


def _derive_accent_tint(accent_hex: str, polarity: str) -> str:
    r, g, b = _hex_to_rgb(accent_hex)
    if polarity == "dark":
        return f"rgba({r}, {g}, {b}, 0.16)"
    nr = round(255 * 0.91 + r * 0.09)
    ng = round(255 * 0.91 + g * 0.09)
    nb = round(255 * 0.91 + b * 0.09)
    return _rgb_to_hex(nr, ng, nb)


def ensure_wcag_palette(
    theme_def: dict[str, Any],
    *,
    min_accent_cr: float = 4.65,
    min_ink_cr: float = 7.0,
) -> dict[str, Any]:
    """校正双极性主题亮/暗两套色板的对比度，并补充完整 12 项 POLARITY_KEYS。"""
    from .themes import DEFAULT_THEME_ID, POLARITY_KEYS, THEMES, contrast_ratio

    out = copy.deepcopy(theme_def)
    base_id = str(out.get("base_aesthetic") or DEFAULT_THEME_ID).strip().lower()
    if base_id not in THEMES:
        base_id = DEFAULT_THEME_ID
    base_th = THEMES[base_id]
    out["base_aesthetic"] = base_id

    for pol in ("light", "dark"):
        pal = dict(base_th[pol])
        raw_pol = out.get(pol)
        if isinstance(raw_pol, dict):
            pal.update({k: v for k, v in raw_pol.items() if v is not None and str(v).strip()})

        bg = _norm_hex(pal.get("bg", base_th[pol]["bg"]), base_th[pol]["bg"])
        bg_2 = _norm_hex(pal.get("bg_2", base_th[pol]["bg_2"]), base_th[pol]["bg_2"])
        ink = _adjust_hex_for_contrast(pal.get("ink", base_th[pol]["ink"]), bg, polarity=pol, min_ratio=min_ink_cr)
        accent = _adjust_hex_for_contrast(pal.get("accent", base_th[pol]["accent"]), bg, polarity=pol, min_ratio=min_accent_cr)
        accent_2 = _norm_hex(pal.get("accent_2", ""), _derive_accent_2(accent, pol))
        if contrast_ratio(accent_2, bg) < 3.0:
            accent_2 = _derive_accent_2(accent, pol)
        accent_tint = pal.get("accent_tint") or _derive_accent_tint(accent, pol)
        br, bg_g, bb = _hex_to_rgb(bg)

        pal["bg"] = bg
        pal["bg_2"] = bg_2
        pal["ink"] = ink
        pal["accent"] = accent
        pal["accent_2"] = accent_2
        pal["accent_tint"] = accent_tint
        pal["scrim_rgb"] = f"{br}, {bg_g}, {bb}"
        for k in POLARITY_KEYS:
            if not pal.get(k):
                pal[k] = base_th[pol][k]
        out[pol] = pal

    out.setdefault("surface", dict(base_th["surface"]))
    out.setdefault("type", dict(base_th["type"]))
    out.setdefault("motion_feel", base_th.get("motion_feel", "snappy"))
    out.setdefault("radius", dict(base_th.get("radius") or {"card": 16, "frame": 14, "pill": 999}))
    out.setdefault("subtitle", base_th.get("subtitle", "capsule_dark"))
    out.setdefault("genre_refs", list(base_th.get("genre_refs") or ["custom"]))

    out["wcag"] = {
        "light_accent": round(contrast_ratio(out["light"]["accent"], out["light"]["bg"]), 2),
        "dark_accent": round(contrast_ratio(out["dark"]["accent"], out["dark"]["bg"]), 2),
        "light_ink": round(contrast_ratio(out["light"]["ink"], out["light"]["bg"]), 2),
        "dark_ink": round(contrast_ratio(out["dark"]["ink"], out["dark"]["bg"]), 2),
    }
    return out


# ---------------------------------------------------------------------------
# 1. 可扩展自定义视觉风格库（收藏 / 混搭持久化）
# ---------------------------------------------------------------------------

def list_custom_styles(styles_dir: Path | None = None) -> dict[str, dict[str, Any]]:
    """读取全部本地收藏/混搭的自定义双极性主题。"""
    root = Path(styles_dir) if styles_dir is not None else CUSTOM_STYLES_DIR
    if not root.is_dir():
        return {}
    out: dict[str, dict[str, Any]] = {}
    for fp in sorted(root.glob("*.json")):
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        sid = sanitize_style_id(data.get("id") or fp.stem)
        data["id"] = sid
        data["is_custom"] = True
        data["file_path"] = str(fp)
        out[sid] = data
    return out


def load_custom_style(style_id: str, styles_dir: Path | None = None) -> dict[str, Any] | None:
    sid = sanitize_style_id(style_id)
    root = Path(styles_dir) if styles_dir is not None else CUSTOM_STYLES_DIR
    fp = root / f"{sid}.json"
    if not fp.is_file():
        return None
    data = json.loads(fp.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return None
    data["id"] = sid
    data["is_custom"] = True
    data["file_path"] = str(fp)
    return data


def save_custom_style(
    style_def: dict[str, Any],
    *,
    style_id: str | None = None,
    styles_dir: Path | None = None,
) -> dict[str, Any]:
    """经 WCAG 校验后将自定义/收藏/混搭风格持久化写入私人风格库。"""
    from .themes import THEMES

    root = Path(styles_dir) if styles_dir is not None else CUSTOM_STYLES_DIR
    root.mkdir(parents=True, exist_ok=True)

    raw_id = style_id or style_def.get("id") or style_def.get("label") or "custom_style"
    sid = sanitize_style_id(str(raw_id))
    if sid in THEMES:
        sid = f"{sid}_custom"

    normalized = ensure_wcag_palette(style_def)
    normalized["id"] = sid
    normalized["label"] = str(normalized.get("label") or sid)
    normalized["is_custom"] = True
    normalized.setdefault("origin", "custom")
    normalized["updated_at"] = datetime.now(timezone.utc).isoformat()

    out_path = root / f"{sid}.json"
    write_payload = {k: v for k, v in normalized.items() if k != "file_path"}
    out_path.write_text(json.dumps(write_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    normalized["file_path"] = str(out_path)
    return normalized


def delete_custom_style(style_id: str, styles_dir: Path | None = None) -> bool:
    sid = sanitize_style_id(style_id)
    root = Path(styles_dir) if styles_dir is not None else CUSTOM_STYLES_DIR
    fp = root / f"{sid}.json"
    if fp.is_file():
        fp.unlink()
        return True
    return False


def save_style_from_reference(
    ref_path: str | Path,
    *,
    style_id: str | None = None,
    label: str | None = None,
    base_theme: str | None = None,
    surface_light: str | None = None,
    surface_dark: str | None = None,
    notes: str = "",
    styles_dir: Path | None = None,
) -> dict[str, Any]:
    """从爆款参考截图或视频自动反推配色与极性，校正对比度后永久收编进私人风格库。"""
    from .lookdev import analyze_reference_style
    from .themes import THEMES

    src = Path(ref_path).resolve()
    work_dir = (Path(styles_dir) if styles_dir is not None else CUSTOM_STYLES_DIR) / "_ref_cache"
    work_dir.mkdir(parents=True, exist_ok=True)
    analysis = analyze_reference_style(src, work_dir)
    pal = analysis["palette"]
    rec_base = str(base_theme or analysis.get("recommended_base_aesthetic") or "saas_violet").strip().lower()
    if rec_base not in THEMES:
        rec_base = "saas_violet"
    base_def = copy.deepcopy(THEMES[rec_base])

    sid = sanitize_style_id(style_id or f"ref_{src.stem}")
    style_label = label or f"收藏参考 · {src.stem}"

    # 用对标反推的主色与背景色构建双极性完整皮肤，并保留基础主题的高级结构令牌
    bg_l = pal.get("bg_light") or base_def["light"]["bg"]
    bg_d = pal.get("bg_dark") or base_def["dark"]["bg"]
    accent_light = _adjust_hex_for_contrast(pal["accent"], bg_l, polarity="light", min_ratio=4.65)
    accent_dark = _adjust_hex_for_contrast(pal.get("accent_text") or pal["accent"], bg_d, polarity="dark", min_ratio=4.65)
    base_def["light"].update(
        {
            "bg": bg_l,
            "ink": pal.get("ink_light") or base_def["light"]["ink"],
            "muted": pal.get("muted_light") or base_def["light"]["muted"],
            "accent": accent_light,
            "accent_2": _derive_accent_2(accent_light, "light"),
            "accent_tint": _derive_accent_tint(accent_light, "light"),
        }
    )
    base_def["dark"].update(
        {
            "bg": bg_d,
            "ink": pal.get("ink_dark") or base_def["dark"]["ink"],
            "muted": pal.get("muted_dark") or base_def["dark"]["muted"],
            "accent": accent_dark,
            "accent_2": _derive_accent_2(accent_dark, "dark"),
            "accent_tint": _derive_accent_tint(accent_dark, "dark"),
        }
    )
    if surface_light:
        base_def["surface"]["light"] = surface_light
    if surface_dark:
        base_def["surface"]["dark"] = surface_dark

    style_payload: dict[str, Any] = {
        **base_def,
        "id": sid,
        "label": style_label,
        "base_aesthetic": rec_base,
        "origin": "reference_capture",
        "source_ref": str(src),
        "dominant_polarity": analysis["dominant_theme"],
        "subtitle": analysis.get("recommended_subtitle_style", base_def.get("subtitle", "capsule_dark")),
        "notes": notes or f"由对标素材 {src.name} 自动反推入库（主色 {analysis['extracted_accent_hex']}）",
        "genre_refs": list(dict.fromkeys([*(base_def.get("genre_refs") or []), "reference"])),
    }
    saved = save_custom_style(style_payload, style_id=sid, styles_dir=styles_dir)
    saved["ref_analysis"] = analysis
    return saved


# ---------------------------------------------------------------------------
# 2. 5 轴风格基因混搭裂变器（Style Remix）
# ---------------------------------------------------------------------------

def remix_themes(
    source_ids: list[str],
    *,
    count: int = 8,
    seed: str = "remix",
    profile: dict[str, Any] | None = None,
    styles_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """将 2-5 套基础风格拆解为 5 组正交视觉基因并交叉排列组合，裂变出高可读性新皮肤。"""
    from .themes import THEMES, get_theme, list_themes

    custom_map = list_custom_styles(styles_dir=styles_dir)
    valid_sources: list[tuple[str, dict[str, Any]]] = []
    for raw_id in source_ids:
        tid = str(raw_id or "").strip().lower()
        if tid in THEMES:
            valid_sources.append((tid, get_theme(tid)))
        elif tid in custom_map:
            valid_sources.append((tid, copy.deepcopy(custom_map[tid])))
        else:
            fh_th = load_film_history_theme(tid)
            if fh_th is not None:
                valid_sources.append((fh_th["id"], fh_th))

    if len(valid_sources) < 2:
        # 自动补齐到至少 3 套反差风格
        defaults = ["saas_violet", "archival_paper", "midnight_blueprint", "editorial_mono", "porcelain_jade"]
        for d in defaults:
            if len(valid_sources) >= 3:
                break
            if all(k != d for k, _ in valid_sources) and d in THEMES:
                valid_sources.append((d, get_theme(d)))

    candidates: list[dict[str, Any]] = []
    n = len(valid_sources)
    seen_sigs: set[str] = set()

    # 两两交叉核心基因：(背景/中性体系 A) × (强调色 B) × (底纹 C) × (字体/手感 D)
    pair_indices: list[tuple[int, int, int, int]] = []
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            k_surf = (i + j + 1) % n
            k_type = (i * 2 + j + 1) % n
            pair_indices.append((i, j, k_surf, k_type))
            # 第二层变体：互换底纹与字体来源，轻松把 3-5 套基础风裂变成 12-20+ 套
            pair_indices.append((i, j, j, i))

    # 确定性洗牌，确保同种子结果可复现
    def _rank(tup: tuple[int, int, int, int]) -> str:
        return hashlib.sha256(f"{seed}|{tup}".encode("utf-8")).hexdigest()

    pair_indices.sort(key=_rank)

    for i_bg, i_acc, i_surf, i_type in pair_indices:
        if len(candidates) >= max(1, int(count)):
            break
        bg_id, bg_th = valid_sources[i_bg]
        acc_id, acc_th = valid_sources[i_acc]
        surf_id, surf_th = valid_sources[i_surf]
        type_id, type_th = valid_sources[i_type]

        sig = f"{bg_id}|{acc_id}|{surf_th['surface']['light']}|{surf_th['surface']['dark']}|{type_th['type']['display']}|{acc_th['motion_feel']}"
        if sig in seen_sigs:
            continue
        seen_sigs.add(sig)

        mixed = copy.deepcopy(bg_th)
        base_aes = str(bg_th.get("base_aesthetic") or bg_id)
        if base_aes not in list_themes():
            base_aes = "saas_violet"

        # 替换双极性强调色基因（来自 acc_th）
        for pol in ("light", "dark"):
            mixed[pol]["accent"] = acc_th[pol]["accent"]
            mixed[pol]["accent_2"] = acc_th[pol]["accent_2"]
            mixed[pol]["accent_tint"] = acc_th[pol]["accent_tint"]

        # 替换底纹、字体与手感基因
        mixed["surface"] = copy.deepcopy(surf_th["surface"])
        mixed["type"] = copy.deepcopy(type_th["type"])
        mixed["motion_feel"] = acc_th.get("motion_feel", bg_th.get("motion_feel", "snappy"))
        mixed["radius"] = copy.deepcopy(type_th.get("radius", bg_th.get("radius")))
        mixed["subtitle"] = bg_th.get("subtitle", "capsule_dark")

        # 若传入创作者个人指纹，则将个人主色/字幕偏好作为最后一层指纹压印
        if isinstance(profile, dict):
            if profile.get("accent_light"):
                mixed["light"]["accent"] = str(profile["accent_light"])
            if profile.get("accent_dark"):
                mixed["dark"]["accent"] = str(profile["accent_dark"])
            if profile.get("subtitle_style"):
                mixed["subtitle"] = str(profile["subtitle_style"])

        short_hash = hashlib.sha256(f"{seed}|{sig}".encode("utf-8")).hexdigest()[:4]
        rid = sanitize_style_id(f"mix_{bg_id[:6]}_{acc_id[:6]}_{short_hash}")
        lineage = {
            "canvas_from": bg_id,
            "accent_from": acc_id,
            "surface_from": surf_id,
            "type_from": type_id,
            "motion_feel": mixed["motion_feel"],
            "profile_applied": profile.get("id") if isinstance(profile, dict) else None,
        }
        mixed["id"] = rid
        mixed["base_aesthetic"] = base_aes
        mixed["label"] = f"混搭 · {bg_th.get('label', bg_id)[:4]}底 × {acc_th.get('label', acc_id)[:4]}色"
        mixed["origin"] = "remix"
        mixed["lineage"] = lineage
        mixed["notes"] = (
            f"画布={bg_id} · 强调色={acc_id} · 底纹={mixed['surface']['light']}/{mixed['surface']['dark']} · "
            f"字体={mixed['type'].get('display')} · 手感={mixed['motion_feel']}"
        )
        candidates.append(ensure_wcag_palette(mixed))

    return candidates


# ---------------------------------------------------------------------------
# 3. 创作者个人指纹档案（Creator Fingerprint Profile）
# ---------------------------------------------------------------------------

def list_creator_profiles(profiles_dir: Path | None = None) -> dict[str, dict[str, Any]]:
    root = Path(profiles_dir) if profiles_dir is not None else CREATOR_PROFILES_DIR
    if not root.is_dir():
        return {}
    out: dict[str, dict[str, Any]] = {}
    for fp in sorted(root.glob("*.json")):
        if fp.name == ACTIVE_PROFILE_FILENAME or fp.name.startswith("_"):
            continue
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        pid = sanitize_style_id(data.get("id") or fp.stem, prefix="profile")
        data["id"] = pid
        data["file_path"] = str(fp)
        out[pid] = data
    return out


def get_active_creator_profile_id(profiles_dir: Path | None = None) -> str | None:
    """读取当前激活的默认创作者个人指纹 ID（若未设置则返回 None）。"""
    root = Path(profiles_dir) if profiles_dir is not None else CREATOR_PROFILES_DIR
    fp = root / ACTIVE_PROFILE_FILENAME
    if not fp.is_file():
        return None
    try:
        data = json.loads(fp.read_text(encoding="utf-8"))
        pid = str(data.get("active_id") or "").strip()
        return sanitize_style_id(pid, prefix="profile") if pid else None
    except Exception:
        return None


def set_active_creator_profile(profile_id: str | None, *, profiles_dir: Path | None = None) -> str | None:
    """设置或清除默认激活的创作者个人指纹（传入空值/none 则清除激活）。"""
    root = Path(profiles_dir) if profiles_dir is not None else CREATOR_PROFILES_DIR
    root.mkdir(parents=True, exist_ok=True)
    fp = root / ACTIVE_PROFILE_FILENAME
    raw = str(profile_id or "").strip()
    if not raw or raw.lower() in ("none", "off", "clear"):
        if fp.is_file():
            fp.unlink()
        return None
    pid = sanitize_style_id(raw, prefix="profile")
    if load_creator_profile(pid, profiles_dir=root) is None:
        raise FileNotFoundError(f"找不到要激活的个人指纹档案: {pid}")
    fp.write_text(
        json.dumps(
            {"active_id": pid, "updated_at": datetime.now(timezone.utc).isoformat()},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return pid


def load_active_creator_profile(profiles_dir: Path | None = None) -> dict[str, Any] | None:
    """加载当前激活的创作者个人指纹档案。"""
    pid = get_active_creator_profile_id(profiles_dir=profiles_dir)
    if not pid:
        return None
    return load_creator_profile(pid, profiles_dir=profiles_dir)


def load_creator_profile(profile_id: str, profiles_dir: Path | None = None) -> dict[str, Any] | None:
    pid = sanitize_style_id(profile_id, prefix="profile")
    root = Path(profiles_dir) if profiles_dir is not None else CREATOR_PROFILES_DIR
    fp = root / f"{pid}.json"
    if not fp.is_file():
        return None
    data = json.loads(fp.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return None
    data["id"] = pid
    data["file_path"] = str(fp)
    return data


def save_creator_profile(
    profile: dict[str, Any],
    *,
    profile_id: str | None = None,
    profiles_dir: Path | None = None,
) -> dict[str, Any]:
    """创建或更新创作者个人指纹档案（专属色、IP 形象、角标、字幕、节奏与动效增强偏好）。"""
    root = Path(profiles_dir) if profiles_dir is not None else CREATOR_PROFILES_DIR
    root.mkdir(parents=True, exist_ok=True)

    pid = sanitize_style_id(str(profile_id or profile.get("id") or profile.get("name") or "creator"), prefix="profile")
    motion_boost = str(profile.get("motion_boost") or "engaging").strip().lower()
    if motion_boost not in ("standard", "engaging", "high"):
        motion_boost = "engaging"

    payload: dict[str, Any] = {
        "id": pid,
        "name": str(profile.get("name") or pid),
        "brand": str(profile.get("brand") or profile.get("name") or pid.upper()),
        "base_aesthetic": str(profile.get("base_aesthetic") or "saas_violet").strip().lower(),
        "accent_light": _norm_hex(profile["accent_light"]) if profile.get("accent_light") else "",
        "accent_dark": _norm_hex(profile["accent_dark"]) if profile.get("accent_dark") else "",
        "surface_light": str(profile.get("surface_light") or "").strip(),
        "surface_dark": str(profile.get("surface_dark") or "").strip(),
        "type_display": str(profile.get("type_display") or "").strip(),
        "motion_feel": str(profile.get("motion_feel") or "").strip(),
        "subtitle_style": str(profile.get("subtitle_style") or "").strip(),
        "editing_style": str(profile.get("editing_style") or "xiaolin").strip().lower(),
        "motion_boost": motion_boost,
        "ip_character_path": str(profile.get("ip_character_path") or "").strip(),
        "avatar_path": str(profile.get("avatar_path") or "").strip(),
        "corner_badge": str(profile.get("corner_badge") or "").strip(),
        "preferred_bgm": str(profile.get("preferred_bgm") or "").strip(),
        "outro_cta": str(profile.get("outro_cta") or "").strip(),
        "signature_moves": [str(x).strip() for x in (profile.get("signature_moves") or []) if str(x).strip()],
        "notes": str(profile.get("notes") or "").strip(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    out_path = root / f"{pid}.json"
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    payload["file_path"] = str(out_path)
    return payload


def apply_profile_to_meta(
    meta: dict[str, Any],
    profile: dict[str, Any] | str | None,
    *,
    profiles_dir: Path | None = None,
) -> dict[str, Any]:
    """将创作者个人指纹无损叠加到 storyboard.meta，保持已有显式设置优先或平滑覆盖。"""
    from .themes import get_theme

    out = copy.deepcopy(meta or {})
    if not profile:
        return out
    prof = load_creator_profile(profile, profiles_dir=profiles_dir) if isinstance(profile, str) else dict(profile)
    if not prof:
        return out

    if prof.get("brand") and not out.get("brand"):
        out["brand"] = str(prof["brand"])
    if prof.get("base_aesthetic") and not out.get("aesthetic"):
        out["aesthetic"] = str(prof["base_aesthetic"])
    if prof.get("editing_style") and not out.get("editing_style"):
        out["editing_style"] = str(prof["editing_style"])
    if prof.get("motion_boost") and not out.get("motion_boost"):
        out["motion_boost"] = str(prof["motion_boost"])

    # 构建指纹级 theme_overrides（保证对比度安全）
    aes_id = str(out.get("aesthetic") or prof.get("base_aesthetic") or "saas_violet")
    base_th = get_theme(aes_id)
    ov = copy.deepcopy(out.get("theme_overrides") or {})
    if prof.get("accent_light"):
        safe_l = _adjust_hex_for_contrast(prof["accent_light"], base_th["light"]["bg"], polarity="light")
        ov.setdefault("light", {})["accent"] = safe_l
        ov["light"]["accent_2"] = _derive_accent_2(safe_l, "light")
        ov["light"]["accent_tint"] = _derive_accent_tint(safe_l, "light")
    if prof.get("accent_dark"):
        safe_d = _adjust_hex_for_contrast(prof["accent_dark"], base_th["dark"]["bg"], polarity="dark")
        ov.setdefault("dark", {})["accent"] = safe_d
        ov["dark"]["accent_2"] = _derive_accent_2(safe_d, "dark")
        ov["dark"]["accent_tint"] = _derive_accent_tint(safe_d, "dark")
    if prof.get("surface_light"):
        ov.setdefault("surface", {})["light"] = prof["surface_light"]
    if prof.get("surface_dark"):
        ov.setdefault("surface", {})["dark"] = prof["surface_dark"]
    if prof.get("type_display"):
        ov.setdefault("type", {})["display"] = prof["type_display"]
    if prof.get("motion_feel"):
        ov["motion_feel"] = prof["motion_feel"]
    if ov:
        out["theme_overrides"] = ov

    if prof.get("subtitle_style"):
        sub = dict(out.get("subtitle") or {})
        sub["style"] = prof["subtitle_style"]
        out["subtitle"] = sub

    out["creator_profile"] = {
        "id": prof.get("id", ""),
        "name": prof.get("name", ""),
        "corner_badge": prof.get("corner_badge", ""),
        "ip_character_path": prof.get("ip_character_path", ""),
        "avatar_path": prof.get("avatar_path", ""),
        "signature_moves": list(prof.get("signature_moves") or []),
        "outro_cta": prof.get("outro_cta", ""),
    }
    return out


# ---------------------------------------------------------------------------
# 4. Motion Prompt 264 项词典 & 200 年影像史风格词典检索 + 外部导入
# ---------------------------------------------------------------------------

def load_motion_prompt_catalog(path: Path | None = None) -> dict[str, Any]:
    fp = Path(path) if path is not None else MOTION_PROMPT_CATALOG_PATH
    if not fp.is_file():
        return {"source": "showheyohtaki/motion-prompt", "license": "MIT", "count": 0, "packs": [], "items": []}
    data = json.loads(fp.read_text(encoding="utf-8"))
    for it in data.get("items") or []:
        bridge = ENGINE_BRIDGE_MAP.get(str(it.get("id") or ""))
        if bridge:
            it["engine_bridge"] = dict(bridge)
    return data


def search_motion_prompts(
    query: str = "",
    *,
    pack: str = "",
    bridged_only: bool = False,
    limit: int = 24,
) -> list[dict[str, Any]]:
    """按编号（如 #032）、中英文名、分类或提示词检索 264 项 Motion Prompt 词典。"""
    cat = load_motion_prompt_catalog()
    q = str(query or "").strip().lower()
    pk = str(pack or "").strip().lower()
    out: list[dict[str, Any]] = []
    for it in cat.get("items") or []:
        if pk and str(it.get("pack", "")).lower() != pk:
            continue
        if bridged_only and not it.get("engine_bridge"):
            continue
        if q:
            hay = " ".join(
                str(it.get(k) or "")
                for k in ("id", "slug", "pack", "category_zh", "name_zh", "name_en", "meaning_zh", "prompt_zh", "prompt_en")
            ).lower()
            if q not in hay:
                continue
        out.append(it)
        if len(out) >= max(1, int(limit)):
            break
    return out


def load_film_history_styles(path: Path | None = None) -> dict[str, Any]:
    fp = Path(path) if path is not None else FILM_HISTORY_STYLES_PATH
    if not fp.is_file():
        return {"title": "影像艺术史风格库", "eras": [], "styles": []}
    data = json.loads(fp.read_text(encoding="utf-8"))
    # 同时合并用户通过 import 导入的扩展影像风格集
    extra_fp = ASSETS_VISUAL_LIBRARY_DIR / "film_history_imported.json"
    if path is None and extra_fp.is_file():
        try:
            extra = json.loads(extra_fp.read_text(encoding="utf-8"))
            seen = {s.get("id") for s in (data.get("styles") or [])}
            for s in extra.get("styles") or []:
                if s.get("id") not in seen:
                    data.setdefault("styles", []).append(s)
                    seen.add(s.get("id"))
        except Exception:
            pass
    return data


def search_film_history_styles(query: str = "", *, era: str = "", limit: int = 24) -> list[dict[str, Any]]:
    data = load_film_history_styles()
    q = str(query or "").strip().lower()
    era_f = str(era or "").strip().lower()
    out: list[dict[str, Any]] = []
    for st in data.get("styles") or []:
        if era_f and str(st.get("era", "")).lower() != era_f:
            continue
        if q:
            hay = " ".join(
                [
                    str(st.get("id") or ""),
                    str(st.get("year") or ""),
                    str(st.get("name_zh") or ""),
                    str(st.get("name_en") or ""),
                    str(st.get("desc_zh") or ""),
                    str(st.get("prompt_zh") or ""),
                    str(st.get("prompt_en") or ""),
                    " ".join(st.get("tags") or []),
                ]
            ).lower()
            if q not in hay:
                continue
        out.append(st)
        if len(out) >= max(1, int(limit)):
            break
    return out


def import_external_visual_styles(source_path: str | Path) -> dict[str, Any]:
    """支持将外部整理的视觉风格表（JSON 或 CSV，如 504 种视觉风格清单）一键导入本地图鉴库。"""
    src = Path(source_path).resolve()
    if not src.is_file():
        raise FileNotFoundError(f"找不到要导入的风格文件: {src}")

    raw_rows: list[dict[str, Any]] = []
    if src.suffix.lower() == ".csv":
        with src.open("r", encoding="utf-8-sig", newline="") as fh:
            raw_rows = list(csv.DictReader(fh))
    else:
        parsed = json.loads(src.read_text(encoding="utf-8"))
        if isinstance(parsed, list):
            raw_rows = [r for r in parsed if isinstance(r, dict)]
        elif isinstance(parsed, dict):
            raw_rows = [r for r in (parsed.get("styles") or parsed.get("items") or []) if isinstance(r, dict)]

    extra_fp = ASSETS_VISUAL_LIBRARY_DIR / "film_history_imported.json"
    existing: dict[str, Any] = {"styles": []}
    if extra_fp.is_file():
        try:
            existing = json.loads(extra_fp.read_text(encoding="utf-8"))
        except Exception:
            existing = {"styles": []}

    by_id = {str(s.get("id")): s for s in (existing.get("styles") or []) if s.get("id")}
    added = 0
    for idx, row in enumerate(raw_rows):
        name_zh = str(row.get("name_zh") or row.get("name") or row.get("title") or "").strip()
        name_en = str(row.get("name_en") or row.get("english") or name_zh).strip()
        if not name_zh and not name_en:
            continue
        sid = sanitize_style_id(str(row.get("id") or f"imp_{idx + 1}_{name_en or name_zh}"), prefix="imp")
        pal = row.get("palette")
        if isinstance(pal, str):
            pal = [p.strip() for p in re.split(r"[,;\s]+", pal) if _HEX_RE.match(p.strip())]
        if not isinstance(pal, list) or len(pal) < 2:
            pal = ["#18171A", "#3B3946", "#8554E8", "#F6F5FB"]
        tags = row.get("tags")
        if isinstance(tags, str):
            tags = [t.strip() for t in re.split(r"[,，;/\s]+", tags) if t.strip()]
        entry = {
            "id": sid,
            "era": str(row.get("era") or "vibe_2020").strip(),
            "year": str(row.get("year") or "Custom").strip(),
            "name_zh": name_zh or name_en,
            "name_en": name_en or name_zh,
            "tags": list(tags or ["导入收藏"]),
            "palette": pal[:4],
            "recommended_theme": str(row.get("recommended_theme") or "saas_violet").strip(),
            "recommended_surface": str(row.get("recommended_surface") or "clean").strip(),
            "desc_zh": str(row.get("desc_zh") or row.get("desc") or row.get("description") or "").strip(),
            "prompt_zh": str(row.get("prompt_zh") or row.get("prompt") or "").strip(),
            "prompt_en": str(row.get("prompt_en") or row.get("prompt") or "").strip(),
            "imported_from": src.name,
        }
        if sid not in by_id:
            added += 1
        by_id[sid] = entry

    extra_fp.parent.mkdir(parents=True, exist_ok=True)
    extra_fp.write_text(
        json.dumps({"styles": list(by_id.values())}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {"imported_file": str(src), "added": added, "total_imported": len(by_id), "storage_path": str(extra_fp)}


# ---------------------------------------------------------------------------
# 5. 48 套影像艺术史风格实时编译为可渲染双极性主题 + 智能推荐
# ---------------------------------------------------------------------------

_ERA_DEFAULTS: dict[str, dict[str, Any]] = {
    "pioneer_1826": {"type_display": "serif_cn", "motion_feel": "editorial", "subtitle": "minimal_low"},
    "modern_1900": {"type_display": "serif_cn", "motion_feel": "editorial", "subtitle": "capsule_dark"},
    "analog_1950": {"type_display": "sans_cn", "motion_feel": "editorial", "subtitle": "capsule_dark"},
    "neon_1980": {"type_display": "sans_cn", "motion_feel": "snappy", "subtitle": "capsule_dark"},
    "cinema_2000": {"type_display": "serif_cn", "motion_feel": "cinematic", "subtitle": "minimal_low"},
    "vibe_2020": {"type_display": "sans_cn", "motion_feel": "snappy", "subtitle": "capsule_dark"},
    "eastern": {"type_display": "serif_cn", "motion_feel": "editorial", "subtitle": "minimal_low"},
    "optics": {"type_display": "sans_cn", "motion_feel": "cinematic", "subtitle": "capsule_dark"},
}

_FILM_HISTORY_THEME_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def _hex_hls(hx: str) -> tuple[float, float, float]:
    r, g, b = _hex_to_rgb(hx)
    return colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)


def _tint_bg_from_hex(hx: str, *, target_l: float, max_sat: float) -> str:
    h, _, s = _hex_hls(hx)
    ns = min(max_sat, max(0.03, s * 0.55))
    r, g, b = colorsys.hls_to_rgb(h, target_l, ns)
    return _rgb_to_hex(round(r * 255), round(g * 255), round(b * 255))


def compile_film_history_style(style_or_id: str | dict[str, Any]) -> dict[str, Any] | None:
    """将 48 套影像艺术史（含外部导入扩展库）任意条目实时编译为 WCAG 合规双极性主题。"""
    from .themes import DEFAULT_THEME_ID, THEMES

    entry: dict[str, Any] | None = None
    if isinstance(style_or_id, dict):
        entry = dict(style_or_id)
    else:
        sid = str(style_or_id or "").strip().lower()
        if not sid:
            return None
        for st in load_film_history_styles().get("styles") or []:
            if str(st.get("id") or "").strip().lower() == sid:
                entry = dict(st)
                break
    if not entry:
        return None

    sid = sanitize_style_id(str(entry.get("id") or entry.get("name_en") or "fh_style"), prefix="fh")
    base_aes = str(entry.get("recommended_theme") or DEFAULT_THEME_ID).strip().lower()
    if base_aes not in THEMES:
        base_aes = DEFAULT_THEME_ID
    base_th = copy.deepcopy(THEMES[base_aes])

    raw_pal = [_norm_hex(c) for c in (entry.get("palette") or []) if _HEX_RE.match(str(c or "").strip())]
    if len(raw_pal) < 2:
        raw_pal = [base_th["dark"]["bg"], base_th["light"]["accent"], base_th["dark"]["accent"], base_th["light"]["bg"]]

    scored_pal = [(c, *_hex_hls(c)) for c in raw_pal]  # (hex, h, l, s)
    lightest = max(scored_pal, key=lambda x: x[2])
    darkest = min(scored_pal, key=lambda x: x[2])
    # 强调色：优先挑中高饱和度的色块（排除纯白/纯黑）
    chromatic = [x for x in scored_pal if 0.12 <= x[2] <= 0.88] or scored_pal
    primary_acc = max(chromatic, key=lambda x: (x[3], 1.0 - abs(x[2] - 0.5)))

    light_bg = lightest[0] if lightest[2] >= 0.84 else _tint_bg_from_hex(lightest[0], target_l=0.955, max_sat=0.22)
    light_bg2 = _tint_bg_from_hex(light_bg, target_l=max(0.86, _hex_hls(light_bg)[1] - 0.045), max_sat=0.24)
    dark_bg = darkest[0] if darkest[2] <= 0.16 else _tint_bg_from_hex(darkest[0], target_l=0.075, max_sat=0.35)
    dark_bg2 = _tint_bg_from_hex(dark_bg, target_l=min(0.20, _hex_hls(dark_bg)[1] + 0.055), max_sat=0.38)

    # 选择双极性强调色（尽量保留流派原色相，亮/暗各做对比度安全守护）
    acc_hex = primary_acc[0]
    dark_acc_cands = [x for x in chromatic if x[2] >= 0.45 and x[3] >= 0.22]
    dark_acc_hex = max(dark_acc_cands, key=lambda x: x[3])[0] if dark_acc_cands else acc_hex

    rec_surf = str(entry.get("recommended_surface") or base_th["surface"]["light"]).strip()
    era_cfg = _ERA_DEFAULTS.get(str(entry.get("era") or "").strip(), {})

    compiled_raw: dict[str, Any] = {
        "id": sid,
        "label": f"{entry.get('name_zh') or sid} ({entry.get('year') or '经典'})",
        "base_aesthetic": base_aes,
        "origin": "film_history",
        "film_history_id": sid,
        "film_history_era": str(entry.get("era") or ""),
        "film_history_year": str(entry.get("year") or ""),
        "film_history_prompt_zh": str(entry.get("prompt_zh") or ""),
        "film_history_prompt_en": str(entry.get("prompt_en") or ""),
        "light": {
            **base_th["light"],
            "bg": light_bg,
            "bg_2": light_bg2,
            "accent": acc_hex,
        },
        "dark": {
            **base_th["dark"],
            "bg": dark_bg,
            "bg_2": dark_bg2,
            "accent": dark_acc_hex,
        },
        "surface": {
            "light": rec_surf,
            "dark": rec_surf if rec_surf in ("film_grain", "blueprint_grid", "deep_glow_grid", "paper_grain", "editorial_lines") else base_th["surface"]["dark"],
        },
        "type": {
            **base_th["type"],
            "display": era_cfg.get("type_display", base_th["type"].get("display", "sans_cn")),
        },
        "motion_feel": era_cfg.get("motion_feel", base_th.get("motion_feel", "editorial")),
        "radius": copy.deepcopy(base_th.get("radius") or {"card": 14, "frame": 12, "pill": 999}),
        "subtitle": era_cfg.get("subtitle", base_th.get("subtitle", "capsule_dark")),
        "genre_refs": list(entry.get("tags") or [])[:4] or ["film_history"],
        "notes": str(entry.get("desc_zh") or ""),
    }
    return ensure_wcag_palette(compiled_raw)


def load_film_history_theme(style_id: str) -> dict[str, Any] | None:
    """按影像艺术史 ID（如 fh_19_wong_kar_wai）加载并缓存实时编译的双极性主题。"""
    sid = str(style_id or "").strip().lower()
    if not sid:
        return None
    try:
        mtime = FILM_HISTORY_STYLES_PATH.stat().st_mtime if FILM_HISTORY_STYLES_PATH.is_file() else 0.0
        extra_fp = ASSETS_VISUAL_LIBRARY_DIR / "film_history_imported.json"
        if extra_fp.is_file():
            mtime = max(mtime, extra_fp.stat().st_mtime)
    except Exception:
        mtime = 0.0
    cached = _FILM_HISTORY_THEME_CACHE.get(sid)
    if cached and cached[0] == mtime:
        return copy.deepcopy(cached[1])
    compiled = compile_film_history_style(sid)
    if compiled is not None:
        _FILM_HISTORY_THEME_CACHE[sid] = (mtime, compiled)
        return copy.deepcopy(compiled)
    return None


def list_film_history_style_ids() -> list[str]:
    """返回全部可编译的影像艺术史风格 ID 列表（含外部导入扩展）。"""
    return [str(st["id"]) for st in (load_film_history_styles().get("styles") or []) if st.get("id")]


_TOPIC_TO_FH_TAGS: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
    (("ai", "提示词", "模型", "agent", "saas", "效率", "工具", "产品", "代码", "自动化"), ("SaaS", "空间", "极简", "蓝图", "科技", "网格", "杂志")),
    (("商业", "财经", "赚钱", "变现", "成本", "roi", "市场", "投资"), ("杂志", "社论", "黑金", "奢华", "瑞士", "网格")),
    (("历史", "科普", "原理", "文化", "故事", "人物", "纪录", "哲学"), ("历史", "科普", "档案", "博物", "电影", "胶片", "手账")),
    (("设计", "审美", "艺术", "摄影", "电影", "画面", "风格", "视觉"), ("包豪斯", "霓虹", "胶片", "构图", "电影", "拼贴", "美学")),
    (("国风", "东方", "中国", "传统", "水墨", "城市"), ("东方", "水墨", "宋代", "敦煌", "民国", "雾都")),
]


def recommend_film_history_styles(
    text: str = "",
    *,
    limit: int = 3,
    seed: str = "",
    exclude_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    """按口播文案与主题语义从 48 套影像艺术史中择优推荐最契合的可渲染风格。"""
    styles = list(load_film_history_styles().get("styles") or [])
    if not styles:
        return []
    excl = {str(x).lower() for x in (exclude_ids or set())}
    low = str(text or "").lower()

    boost_tags: set[str] = set()
    for kws, tags in _TOPIC_TO_FH_TAGS:
        if any(k in low for k in kws):
            boost_tags.update(t.lower() for t in tags)

    scored: list[tuple[float, str, dict[str, Any]]] = []
    for st in styles:
        sid = str(st.get("id") or "").lower()
        if not sid or sid in excl:
            continue
        score = 0.0
        hay = " ".join(
            [
                str(st.get("name_zh") or ""),
                str(st.get("desc_zh") or ""),
                " ".join(st.get("tags") or []),
            ]
        ).lower()
        for tg in boost_tags:
            if tg in hay:
                score += 6.0
        # 直接命中口播字词
        for tg in st.get("tags") or []:
            if tg and str(tg).lower() in low:
                score += 10.0
        # 当代爆款包装 & 高对比流派微加权，同时允许所有年代流派参与竞争
        if st.get("era") in ("vibe_2020", "cinema_2000", "analog_1950", "modern_1900"):
            score += 2.0
        # 确定性种子扰动，防止每次题材相同都锁死同一条影像史风格
        jitter_bytes = hashlib.sha256(f"{seed or low[:40]}|{sid}".encode("utf-8")).digest()
        score += (int.from_bytes(jitter_bytes[:2], "big") / 65535.0) * 5.0
        scored.append((score, sid, st))

    scored.sort(key=lambda x: (-x[0], x[1]))
    return [item[2] for item in scored[: max(1, int(limit))]]


# ---------------------------------------------------------------------------
# 6. 264 项 Motion Prompt 词典 → 镜头级可执行参数自动映射
# ---------------------------------------------------------------------------

def select_motion_prompts_for_scene(
    template_id: str,
    text: str = "",
    *,
    polarity_flipped: bool = False,
    signature_moves: list[str] | None = None,
    has_media: bool = False,
    limit: int = 2,
) -> dict[str, Any]:
    """按镜头原语、口播句意与创作者招牌招式，从 264 项词典选出可执行的动效/运镜/转场参数。"""
    cat = load_motion_prompt_catalog()
    items_by_id = {str(it.get("id")): it for it in (cat.get("items") or []) if it.get("id")}
    tpl = str(template_id or "").strip()
    sig_set = {str(x).strip() for x in (signature_moves or []) if str(x).strip()}
    low = str(text or "").lower()

    matched_ids: list[str] = []
    # 1. 优先匹配直接绑定该原语的桥接词典条目
    for mid, bridge in ENGINE_BRIDGE_MAP.items():
        if tpl and tpl in (bridge.get("templates") or []):
            matched_ids.append(mid)

    # 2. 若创作者指纹配置了招牌动作且与 2D 引擎兼容，优先提升排序
    matched_ids.sort(key=lambda m: (0 if m in sig_set else 1, m))

    # 3. 媒体镜头 / 明暗翻篇补配运镜或转场词典条目
    if has_media:
        if any(k in low for k in ("细节", "放大", "聚焦", "看清", "特写", "核心")):
            if "#028" not in matched_ids:
                matched_ids.append("#028")
        elif "#027" not in matched_ids:
            matched_ids.append("#027")
    if polarity_flipped:
        if "#017" not in matched_ids:
            matched_ids.append("#017")

    # 4. 按句意兜底检索已桥接条目
    if not matched_ids:
        if any(k in low for k in ("对比", "反转", "误区", "换成", "以前", "现在")):
            matched_ids.append("#087")
        elif any(k in low for k in ("步骤", "第一", "第二", "第三", "流程", "大纲")):
            matched_ids.append("#068")
        elif any(k in low for k in ("数据", "倍", "%", "万", "亿")):
            matched_ids.append("#007")
        else:
            matched_ids.append("#001")

    picked_ids = matched_ids[: max(1, int(limit))]
    selected_entries: list[dict[str, Any]] = []
    rec_transition: str | None = None
    rec_variant: str | None = None
    rec_kb_rate: float | None = None

    for mid in picked_ids:
        it = items_by_id.get(mid)
        bridge = ENGINE_BRIDGE_MAP.get(mid) or {}
        if it:
            selected_entries.append(
                {
                    "id": mid,
                    "name_zh": str(it.get("name_zh") or ""),
                    "name_en": str(it.get("name_en") or ""),
                    "pack": str(it.get("pack") or ""),
                    "api": str(bridge.get("api") or ""),
                }
            )
        if not rec_transition and bridge.get("enter_transition"):
            rec_transition = str(bridge["enter_transition"])
        if not rec_variant and bridge.get("variant"):
            rec_variant = str(bridge["variant"])
        if rec_kb_rate is None and bridge.get("kb_rate") is not None:
            rec_kb_rate = float(bridge["kb_rate"])

    return {
        "motion_prompts": selected_entries,
        "recommended_transition": rec_transition,
        "recommended_variant": rec_variant,
        "recommended_kb_rate": rec_kb_rate,
    }
