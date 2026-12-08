"""Tokenized polarized theme system — single source of truth for Stage CSS, VibeKit JS, and Python framing/subtitles.

Every theme defines BOTH ``light`` and ``dark`` polarity tokens so mid-video
polarity flips (bright <-> dark) are native to every aesthetic without changing
the visual family.

Public frozen API (Blueprint §2.3):
- ``THEMES: dict[str, dict]``
- ``POLARITY_KEYS``
- ``list_themes() -> list[str]``
- ``get_theme(theme_id: str, overrides: dict | None = None) -> dict``
- ``get_tokens(theme_id: str, polarity: str, overrides: dict | None = None) -> dict``
- ``render_css_block() -> str``
- ``render_js_tokens() -> str``
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any

POLARITY_KEYS: tuple[str, ...] = (
    "bg",
    "bg_2",
    "ink",
    "muted",
    "card",
    "rim",
    "accent",
    "accent_2",
    "accent_tint",
    "neg",
    "shadow",
    "scrim_rgb",
)

DEFAULT_THEME_ID = "saas_violet"

MOTION_FEELS: dict[str, dict[str, float]] = {
    "snappy": {"dur_scale": 0.85, "overshoot": 1.07, "stagger_ms": 62.0},
    "editorial": {"dur_scale": 1.15, "overshoot": 1.04, "stagger_ms": 80.0},
    "playful": {"dur_scale": 1.00, "overshoot": 1.09, "stagger_ms": 72.0},
    "cinematic": {"dur_scale": 1.30, "overshoot": 1.03, "stagger_ms": 95.0},
}

FONT_FAMILIES: dict[str, str] = {
    "sans_cn": '"KouboSans", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif',
    "serif_cn": '"Songti SC", "STSong", "Noto Serif CJK SC", "SimSun", Georgia, serif',
    "condensed": '"Bahnschrift", "DIN Condensed", "Arial Narrow", "KouboSans", sans-serif',
    "mono": '"JetBrains Mono", "Cascadia Code", "Consolas", "SFMono-Regular", monospace',
    "rounded_cn": '"PingFang SC", "Hiragino Maru Gothic ProN", "Microsoft YaHei UI", "KouboSans", sans-serif',
}

SURFACES: tuple[str, ...] = (
    "clean",
    "clean_hairline",
    "soft_glow",
    "dot_grid",
    "fine_grid",
    "blueprint_grid",
    "paper_grain",
    "paper_soft",
    "film_grain",
    "halftone",
    "vignette_warm",
    "deep_glow_grid",
    "soft_radial",
    "editorial_lines",
)

THEMES: dict[str, dict[str, Any]] = {
    "saas_violet": {
        "label": "白紫 SaaS 高定风",
        "genre_refs": ["ai_tool", "methodology", "saas_explainer"],
        "light": {
            "bg": "#FFFFFF",
            "bg_2": "#F6F5FB",
            "ink": "#14131A",
            "muted": "#666375",
            "card": "#FFFFFF",
            "rim": "rgba(20, 19, 26, 0.11)",
            "accent": "#8554E8",
            "accent_2": "#6D28D9",
            "accent_tint": "#F5F1FF",
            "neg": "#DC2626",
            "shadow": "0 24px 68px rgba(20, 19, 26, 0.08), 0 4px 16px rgba(20, 19, 26, 0.03)",
            "scrim_rgb": "255, 255, 255",
        },
        "dark": {
            "bg": "#18171A",
            "bg_2": "#100F13",
            "ink": "#F8F7FC",
            "muted": "#A39EB5",
            "card": "rgba(31, 29, 38, 0.88)",
            "rim": "rgba(248, 247, 252, 0.14)",
            "accent": "#D6C2FF",
            "accent_2": "#9F7AEA",
            "accent_tint": "rgba(214, 194, 255, 0.15)",
            "neg": "#F87171",
            "shadow": "0 32px 84px rgba(0, 0, 0, 0.58)",
            "scrim_rgb": "24, 23, 26",
        },
        "surface": {"light": "clean", "dark": "soft_glow"},
        "type": {"display": "sans_cn", "body": "sans_cn", "numeric": "condensed", "mono": "mono"},
        "motion_feel": "snappy",
        "radius": {"card": 18, "frame": 16, "pill": 999},
        "subtitle": "capsule_dark",
    },
    "editorial_mono": {
        "label": "社论朱砂极简风",
        "genre_refs": ["commentary", "opinion", "news_magazine"],
        "light": {
            "bg": "#FAFAF7",
            "bg_2": "#F0EFE9",
            "ink": "#151514",
            "muted": "#696760",
            "card": "#FFFFFF",
            "rim": "rgba(21, 21, 20, 0.13)",
            "accent": "#CC2E36",
            "accent_2": "#E5464C",
            "accent_tint": "#FDF0F0",
            "neg": "#B91C1C",
            "shadow": "0 22px 58px rgba(21, 21, 20, 0.075), 0 3px 12px rgba(21, 21, 20, 0.04)",
            "scrim_rgb": "250, 250, 247",
        },
        "dark": {
            "bg": "#111111",
            "bg_2": "#080808",
            "ink": "#F6F5F0",
            "muted": "#A2A09A",
            "card": "rgba(26, 26, 26, 0.90)",
            "rim": "rgba(246, 245, 240, 0.15)",
            "accent": "#FF6B6B",
            "accent_2": "#E5464C",
            "accent_tint": "rgba(255, 107, 107, 0.16)",
            "neg": "#FF8080",
            "shadow": "0 30px 80px rgba(0, 0, 0, 0.65)",
            "scrim_rgb": "17, 17, 17",
        },
        "surface": {"light": "editorial_lines", "dark": "editorial_lines"},
        "type": {"display": "serif_cn", "body": "sans_cn", "numeric": "condensed", "mono": "mono"},
        "motion_feel": "editorial",
        "radius": {"card": 12, "frame": 10, "pill": 999},
        "subtitle": "minimal_low",
    },
    "wallstreet_gold": {
        "label": "黑金华尔街财经风",
        "genre_refs": ["finance", "macro", "business_roi"],
        "light": {
            "bg": "#FAF8F4",
            "bg_2": "#F1ECE2",
            "ink": "#151417",
            "muted": "#6E685F",
            "card": "#FFFFFF",
            "rim": "rgba(21, 20, 23, 0.12)",
            "accent": "#946109",
            "accent_2": "#C88A1E",
            "accent_tint": "#FBF4E4",
            "neg": "#C83E2B",
            "shadow": "0 28px 76px rgba(20, 16, 10, 0.09), 0 4px 16px rgba(20, 16, 10, 0.04)",
            "scrim_rgb": "250, 248, 244",
        },
        "dark": {
            "bg": "#141316",
            "bg_2": "#0B0A0D",
            "ink": "#FAF8F5",
            "muted": "#A39C92",
            "card": "rgba(26, 24, 29, 0.88)",
            "rim": "rgba(250, 248, 245, 0.15)",
            "accent": "#E8B95B",
            "accent_2": "#C88A1E",
            "accent_tint": "rgba(232, 185, 91, 0.17)",
            "neg": "#F26B52",
            "shadow": "0 32px 86px rgba(0, 0, 0, 0.64)",
            "scrim_rgb": "20, 19, 22",
        },
        "surface": {"light": "clean", "dark": "vignette_warm"},
        "type": {"display": "sans_cn", "body": "sans_cn", "numeric": "condensed", "mono": "mono"},
        "motion_feel": "editorial",
        "radius": {"card": 14, "frame": 12, "pill": 999},
        "subtitle": "capsule_dark",
    },
    "cinema_atelier": {
        "label": "曜石匠心电影风",
        "genre_refs": ["storytelling", "documentary", "biography"],
        "light": {
            "bg": "#F5F3EE",
            "bg_2": "#EAE5DB",
            "ink": "#161514",
            "muted": "#726C63",
            "card": "#FCFBF8",
            "rim": "rgba(22, 21, 20, 0.12)",
            "accent": "#8D5E16",
            "accent_2": "#B38032",
            "accent_tint": "#F8F0E0",
            "neg": "#B8432E",
            "shadow": "0 30px 80px rgba(18, 15, 10, 0.10)",
            "scrim_rgb": "245, 243, 238",
        },
        "dark": {
            "bg": "#0B0B0E",
            "bg_2": "#050507",
            "ink": "#F3F1EC",
            "muted": "#9E988E",
            "card": "rgba(21, 21, 26, 0.86)",
            "rim": "rgba(243, 241, 236, 0.14)",
            "accent": "#E9C47F",
            "accent_2": "#B38032",
            "accent_tint": "rgba(233, 196, 127, 0.16)",
            "neg": "#E26A54",
            "shadow": "0 36px 92px rgba(0, 0, 0, 0.72)",
            "scrim_rgb": "11, 11, 14",
        },
        "surface": {"light": "film_grain", "dark": "film_grain"},
        "type": {"display": "serif_cn", "body": "sans_cn", "numeric": "condensed", "mono": "mono"},
        "motion_feel": "cinematic",
        "radius": {"card": 12, "frame": 10, "pill": 999},
        "subtitle": "minimal_low",
    },
    "cyber_prism": {
        "label": "深海棱镜极客风",
        "genre_refs": ["3d_motion", "developer", "architecture"],
        "light": {
            "bg": "#EFF4FB",
            "bg_2": "#E3ECF7",
            "ink": "#0C1424",
            "muted": "#52637C",
            "card": "#FFFFFF",
            "rim": "rgba(12, 20, 36, 0.12)",
            "accent": "#2563EB",
            "accent_2": "#0284C7",
            "accent_tint": "#E6F0FF",
            "neg": "#E11D48",
            "shadow": "0 26px 72px rgba(12, 20, 36, 0.085)",
            "scrim_rgb": "239, 244, 251",
        },
        "dark": {
            "bg": "#030917",
            "bg_2": "#01050E",
            "ink": "#F0F6FF",
            "muted": "#8FA6C7",
            "card": "rgba(11, 22, 44, 0.86)",
            "rim": "rgba(125, 211, 252, 0.20)",
            "accent": "#38BDF8",
            "accent_2": "#60A5FA",
            "accent_tint": "rgba(56, 189, 248, 0.16)",
            "neg": "#FB7185",
            "shadow": "0 32px 88px rgba(0, 4, 16, 0.72)",
            "scrim_rgb": "3, 9, 23",
        },
        "surface": {"light": "fine_grid", "dark": "deep_glow_grid"},
        "type": {"display": "sans_cn", "body": "sans_cn", "numeric": "condensed", "mono": "mono"},
        "motion_feel": "snappy",
        "radius": {"card": 16, "frame": 14, "pill": 999},
        "subtitle": "capsule_dark",
    },
    "gallery_white": {
        "label": "瑞士画廊白蓝风",
        "genre_refs": ["ai_news", "weekly_digest", "editorial_tech"],
        "light": {
            "bg": "#FFFFFF",
            "bg_2": "#F4F6FA",
            "ink": "#12151F",
            "muted": "#5D6475",
            "card": "#FFFFFF",
            "rim": "rgba(18, 21, 31, 0.11)",
            "accent": "#2155E7",
            "accent_2": "#1A42B8",
            "accent_tint": "#EDF2FF",
            "neg": "#DC2626",
            "shadow": "0 20px 56px rgba(18, 21, 31, 0.07), 0 2px 10px rgba(18, 21, 31, 0.03)",
            "scrim_rgb": "255, 255, 255",
        },
        "dark": {
            "bg": "#16171E",
            "bg_2": "#0E0F14",
            "ink": "#F5F7FC",
            "muted": "#9CA3B8",
            "card": "rgba(30, 32, 43, 0.90)",
            "rim": "rgba(245, 247, 252, 0.14)",
            "accent": "#7FA2FF",
            "accent_2": "#4D7CFE",
            "accent_tint": "rgba(127, 162, 255, 0.16)",
            "neg": "#F87171",
            "shadow": "0 30px 80px rgba(0, 0, 0, 0.62)",
            "scrim_rgb": "22, 23, 30",
        },
        "surface": {"light": "clean_hairline", "dark": "clean_hairline"},
        "type": {"display": "sans_cn", "body": "sans_cn", "numeric": "mono", "mono": "mono"},
        "motion_feel": "snappy",
        "radius": {"card": 14, "frame": 12, "pill": 999},
        "subtitle": "capsule_light",
    },
    "archival_paper": {
        "label": "档案纸 / 浓缩咖啡馆",
        "genre_refs": ["science_explainer", "history", "culture"],
        "light": {
            "bg": "#ECE6DA",
            "bg_2": "#E0D6C4",
            "ink": "#1F1D1A",
            "muted": "#665B4F",
            "card": "#F8F4EC",
            "rim": "rgba(58, 44, 30, 0.18)",
            "accent": "#B63319",
            "accent_2": "#DE4A2B",
            "accent_tint": "#F4DFD5",
            "neg": "#A83B1F",
            "shadow": "0 20px 52px rgba(48, 34, 18, 0.14)",
            "scrim_rgb": "236, 230, 218",
        },
        "dark": {
            "bg": "#1B1613",
            "bg_2": "#060405",
            "ink": "#ECE4D9",
            "muted": "#A69886",
            "card": "rgba(38, 31, 27, 0.88)",
            "rim": "rgba(236, 228, 217, 0.16)",
            "accent": "#C29445",
            "accent_2": "#D4503A",
            "accent_tint": "rgba(194, 148, 69, 0.17)",
            "neg": "#E0634D",
            "shadow": "0 32px 84px rgba(0, 0, 0, 0.64)",
            "scrim_rgb": "27, 22, 19",
        },
        "surface": {"light": "paper_grain", "dark": "vignette_warm"},
        "type": {"display": "serif_cn", "body": "sans_cn", "numeric": "condensed", "mono": "mono"},
        "motion_feel": "editorial",
        "radius": {"card": 10, "frame": 8, "pill": 999},
        "card_border_w": 1.5,
        "subtitle": "minimal_low",
    },
    "midnight_blueprint": {
        "label": "午夜蓝图工程风",
        "genre_refs": ["motion_showcase", "engineering", "deep_tech"],
        "light": {
            "bg": "#E4EDF8",
            "bg_2": "#D5E2F4",
            "ink": "#0C1833",
            "muted": "#44587A",
            "card": "#F5F9FF",
            "rim": "rgba(29, 78, 216, 0.28)",
            "accent": "#1D4ED8",
            "accent_2": "#1846C7",
            "accent_tint": "#DBE8FF",
            "neg": "#D92D20",
            "shadow": "0 14px 36px rgba(12, 28, 72, 0.12)",
            "scrim_rgb": "228, 237, 248",
        },
        "dark": {
            "bg": "#00030E",
            "bg_2": "#050B1E",
            "ink": "#F2F5FF",
            "muted": "#8D9AB8",
            "card": "rgba(12, 19, 38, 0.88)",
            "rim": "rgba(130, 165, 255, 0.26)",
            "accent": "#F5C45A",
            "accent_2": "#4C82FF",
            "accent_tint": "rgba(245, 196, 90, 0.16)",
            "neg": "#FB7185",
            "shadow": "0 34px 92px rgba(0, 0, 0, 0.78)",
            "scrim_rgb": "0, 3, 14",
        },
        "surface": {"light": "blueprint_grid", "dark": "deep_glow_grid"},
        "type": {"display": "mono", "body": "sans_cn", "numeric": "mono", "mono": "mono"},
        "motion_feel": "snappy",
        "radius": {"card": 4, "frame": 4, "pill": 6},
        "card_border_w": 2.0,
        "subtitle": "capsule_dark",
    },
    "porcelain_jade": {
        "label": "青瓷玉润开源风",
        "genre_refs": ["open_source", "product_launch", "indie_app"],
        "light": {
            "bg": "#E2F2EC",
            "bg_2": "#D0E9E0",
            "ink": "#0C211C",
            "muted": "#42635A",
            "card": "#F7FCFA",
            "rim": "rgba(0, 109, 84, 0.18)",
            "accent": "#006D54",
            "accent_2": "#03A27D",
            "accent_tint": "#CEF1E5",
            "neg": "#D9383A",
            "shadow": "0 26px 68px rgba(0, 82, 64, 0.12)",
            "scrim_rgb": "226, 242, 236",
        },
        "dark": {
            "bg": "#091020",
            "bg_2": "#050A14",
            "ink": "#EEF6F8",
            "muted": "#8BA4B4",
            "card": "rgba(16, 27, 46, 0.88)",
            "rim": "rgba(47, 212, 168, 0.22)",
            "accent": "#2FD4A8",
            "accent_2": "#0EA5A0",
            "accent_tint": "rgba(47, 212, 168, 0.16)",
            "neg": "#FB7185",
            "shadow": "0 32px 86px rgba(0, 6, 18, 0.70)",
            "scrim_rgb": "9, 16, 32",
        },
        "surface": {"light": "soft_radial", "dark": "soft_radial"},
        "type": {"display": "rounded_cn", "body": "rounded_cn", "numeric": "condensed", "mono": "mono"},
        "motion_feel": "playful",
        "radius": {"card": 28, "frame": 24, "pill": 999},
        "card_border_w": 1.5,
        "subtitle": "capsule_light",
    },
    "warm_studio": {
        "label": "暖纸手账工作室",
        "genre_refs": ["lifestyle", "tutorial", "creator_diary"],
        "light": {
            "bg": "#F3ECDF",
            "bg_2": "#E8DEC9",
            "ink": "#241D16",
            "muted": "#726456",
            "card": "#FBF7F0",
            "rim": "rgba(36, 29, 22, 0.12)",
            "accent": "#8A5605",
            "accent_2": "#B27717",
            "accent_tint": "#F5E7CF",
            "neg": "#BE3E2A",
            "shadow": "0 22px 58px rgba(52, 36, 18, 0.10)",
            "scrim_rgb": "243, 236, 223",
        },
        "dark": {
            "bg": "#1E1A16",
            "bg_2": "#13100D",
            "ink": "#F6EFE4",
            "muted": "#ABA091",
            "card": "rgba(41, 35, 29, 0.90)",
            "rim": "rgba(246, 239, 228, 0.15)",
            "accent": "#E3B25A",
            "accent_2": "#C98D2B",
            "accent_tint": "rgba(227, 178, 90, 0.17)",
            "neg": "#EC705B",
            "shadow": "0 30px 82px rgba(0, 0, 0, 0.64)",
            "scrim_rgb": "30, 26, 22",
        },
        "surface": {"light": "paper_soft", "dark": "paper_soft"},
        "type": {"display": "rounded_cn", "body": "sans_cn", "numeric": "condensed", "mono": "mono"},
        "motion_feel": "playful",
        "radius": {"card": 20, "frame": 16, "pill": 999},
        "subtitle": "capsule_light",
    },
}


def _hex_to_rgb_str(color: str) -> str:
    s = str(color or "").strip()
    m = re.fullmatch(r"#([0-9a-fA-F]{6})", s)
    if m:
        hx = m.group(1)
        return f"{int(hx[0:2], 16)}, {int(hx[2:4], 16)}, {int(hx[4:6], 16)}"
    m3 = re.fullmatch(r"#([0-9a-fA-F]{3})", s)
    if m3:
        hx = m3.group(1)
        return f"{int(hx[0]*2, 16)}, {int(hx[1]*2, 16)}, {int(hx[2]*2, 16)}"
    return "133, 84, 232"


def _deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        elif v is not None:
            out[k] = copy.deepcopy(v)
    return out


def list_themes() -> list[str]:
    """Return all 10 built-in theme IDs in canonical order."""
    return list(THEMES.keys())


def list_all_themes(include_custom: bool = True, include_film_history: bool = False) -> list[str]:
    """Return built-in theme IDs plus optional persisted custom/remixed and film-history styles."""
    ids = list(THEMES.keys())
    if include_custom:
        try:
            from .visual_library import list_custom_styles

            for cid in list_custom_styles().keys():
                if cid not in ids:
                    ids.append(cid)
        except Exception:
            pass
    if include_film_history:
        try:
            from .visual_library import list_film_history_style_ids

            for fid in list_film_history_style_ids():
                if fid not in ids:
                    ids.append(fid)
        except Exception:
            pass
    return ids


def get_theme(theme_id: str, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return a deep-copied theme definition, merging optional ``meta.theme_overrides``.

    Supports built-in 10 themes, custom/remixed styles in ``assets/visual_library/custom_styles/``,
    and all 48+ film-history styles compiled on-the-fly with WCAG contrast guard.
    Unknown or empty ``theme_id`` safely falls back to ``saas_violet``.
    """
    tid = str(theme_id or "").strip().lower()
    if tid in THEMES:
        base = copy.deepcopy(THEMES[tid])
        base["id"] = tid
    else:
        custom_def: dict[str, Any] | None = None
        if tid:
            try:
                from .visual_library import load_custom_style, load_film_history_theme

                custom_def = load_custom_style(tid)
                if custom_def is None:
                    custom_def = load_film_history_theme(tid)
            except Exception:
                custom_def = None
        if custom_def is not None:
            base = copy.deepcopy(custom_def)
            base["id"] = str(custom_def.get("id") or tid)
        else:
            tid = DEFAULT_THEME_ID
            base = copy.deepcopy(THEMES[tid])
            base["id"] = tid
    if isinstance(overrides, dict) and overrides:
        base = _deep_merge(base, overrides)
        base["id"] = base.get("id") or tid
    return base


def resolve_stage_theme_binding(
    theme_id: str,
    overrides: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    """Resolve any built-in or custom style into ``(builtin_aesthetic_id, merged_theme_overrides)``.

    Ensures ``templates/stage.html`` and ``vibe/vibe_kit.js`` render unlimited custom/remixed styles
    with zero static CSS bloat.
    """
    tid = str(theme_id or "").strip().lower()
    if tid in THEMES:
        return tid, copy.deepcopy(overrides) if isinstance(overrides, dict) else {}
    th = get_theme(tid)
    base_aes = str(th.get("base_aesthetic") or DEFAULT_THEME_ID).strip().lower()
    if base_aes not in THEMES:
        base_aes = DEFAULT_THEME_ID
    merged_ov: dict[str, Any] = {
        "light": copy.deepcopy(th["light"]),
        "dark": copy.deepcopy(th["dark"]),
        "surface": copy.deepcopy(th.get("surface") or {}),
        "type": copy.deepcopy(th.get("type") or {}),
        "motion_feel": th.get("motion_feel", "snappy"),
        "radius": copy.deepcopy(th.get("radius") or {}),
    }
    if isinstance(overrides, dict) and overrides:
        merged_ov = _deep_merge(merged_ov, overrides)
    return base_aes, merged_ov


def get_tokens(
    theme_id: str,
    polarity: str,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Resolve flat polarity tokens (``POLARITY_KEYS`` + surface/type/motion/radius/subtitle)."""
    theme = get_theme(theme_id, overrides=overrides)
    pol = "dark" if str(polarity or "").strip().lower() == "dark" else "light"
    pal = theme[pol]
    feel_name = str(theme.get("motion_feel") or "snappy").strip().lower()
    feel = dict(MOTION_FEELS.get(feel_name, MOTION_FEELS["snappy"]))
    accent_rgb = _hex_to_rgb_str(pal.get("accent", "#8554E8"))

    tokens: dict[str, Any] = {k: pal[k] for k in POLARITY_KEYS}
    tokens.update(
        {
            "theme_id": theme["id"],
            "polarity": pol,
            "label": theme.get("label", theme["id"]),
            "surface": (theme.get("surface") or {}).get(pol, "clean"),
            "type": dict(theme.get("type") or {}),
            "motion_feel": feel_name,
            "motion": feel,
            "radius": dict(theme.get("radius") or {"card": 16, "frame": 14, "pill": 999}),
            "subtitle": theme.get("subtitle", "capsule_dark"),
            "accent_rgb": accent_rgb,
            "accent_soft": f"rgba({accent_rgb}, 0.14)",
        }
    )
    return tokens


def contrast_ratio(hex_a: str, hex_b: str) -> float:
    """Compute WCAG 2.1 contrast ratio between two ``#RRGGBB`` hex colors."""
    def _rel_lum(hx: str) -> float:
        s = hx.strip().lstrip("#")
        if len(s) == 3:
            s = "".join(c * 2 for c in s)
        r, g, b = (int(s[i : i + 2], 16) / 255.0 for i in (0, 2, 4))
        def _lin(v: float) -> float:
            return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
        return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)

    la, lb = _rel_lum(hex_a), _rel_lum(hex_b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _css_key(k: str) -> str:
    return k.replace("_", "-")


def _render_theme_vars(tid: str, theme: dict[str, Any], is_root: bool = False) -> str:
    selectors = []
    if is_root:
        selectors.append(":root")
    selectors.append(f'html[data-aesthetic="{tid}"]')
    selectors.append(f'.koubo-scene[data-aesthetic="{tid}"]')
    lines = [",\n  ".join(selectors) + " {"]

    t_type = theme.get("type") or {}
    disp_font = FONT_FAMILIES.get(t_type.get("display", "sans_cn"), FONT_FAMILIES["sans_cn"])
    body_font = FONT_FAMILIES.get(t_type.get("body", "sans_cn"), FONT_FAMILIES["sans_cn"])
    num_font = FONT_FAMILIES.get(t_type.get("numeric", "condensed"), FONT_FAMILIES["condensed"])
    mono_font = FONT_FAMILIES.get(t_type.get("mono", "mono"), FONT_FAMILIES["mono"])

    feel_name = str(theme.get("motion_feel") or "snappy")
    feel = MOTION_FEELS.get(feel_name, MOTION_FEELS["snappy"])
    rad = theme.get("radius") or {"card": 16, "frame": 14, "pill": 999}

    lines.append(f"    --t-font-display: {disp_font};")
    lines.append(f"    --t-font-body: {body_font};")
    lines.append(f"    --t-font-numeric: {num_font};")
    lines.append(f"    --t-font-mono: {mono_font};")
    lines.append(f"    --font-display: {num_font};")
    lines.append(f"    --t-radius-card: {int(rad.get('card', 16))}px;")
    lines.append(f"    --t-radius-frame: {int(rad.get('frame', 14))}px;")
    lines.append(f"    --t-radius-pill: {int(rad.get('pill', 999))}px;")
    lines.append(f"    --t-card-border-w: {float(theme.get('card_border_w', 1.5)):.1f}px;")
    lines.append(f"    --m-dur-scale: {feel['dur_scale']:.2f};")
    lines.append(f"    --m-overshoot: {feel['overshoot']:.2f};")
    lines.append(f"    --m-stagger-ms: {int(round(feel['stagger_ms']))};")

    for pol in ("light", "dark"):
        pal = theme[pol]
        for k in POLARITY_KEYS:
            lines.append(f"    --th-{pol}-{_css_key(k)}: {pal[k]};")
        lines.append(f"    --th-{pol}-accent-rgb: {_hex_to_rgb_str(pal['accent'])};")

    # Legacy --aes-* aliases mapped from --th-* for zero regression across existing primitives
    lines.extend(
        [
            "    --aes-bg-light: var(--th-light-bg);",
            "    --aes-bg-dark: var(--th-dark-bg);",
            "    --aes-ink-light: var(--th-light-ink);",
            "    --aes-ink-dark: var(--th-dark-ink);",
            "    --aes-muted-light: var(--th-light-muted);",
            "    --aes-muted-dark: var(--th-dark-muted);",
            "    --aes-accent: var(--th-light-accent);",
            "    --aes-accent-2: var(--th-light-accent-2);",
            "    --aes-accent-tint: var(--th-light-accent-tint);",
            "    --aes-accent-soft: rgba(var(--th-light-accent-rgb), 0.14);",
            "    --aes-accent-text: var(--th-dark-accent);",
            "    --aes-neg: var(--th-light-neg);",
            "    --aes-card-light: var(--th-light-card);",
            "    --aes-card-dark: var(--th-dark-card);",
            "    --aes-shadow-light: var(--th-light-shadow);",
            "    --aes-shadow-dark: var(--th-dark-shadow);",
            "    --aes-glow-rgb: var(--th-dark-accent-rgb);",
        ]
    )
    lines.append("  }")
    return "\n  ".join(lines)


def _render_polarity_and_surface_css() -> str:
    return """  /* Runtime polarity scopes (.pol-light / .pol-dark + legacy .is-light-scene / .is-dark-scene) */
  :root,
  .pol-light,
  .is-light-scene {
    --t-bg: var(--th-light-bg);
    --t-bg-2: var(--th-light-bg-2);
    --t-ink: var(--th-light-ink);
    --t-muted: var(--th-light-muted);
    --t-card: var(--th-light-card);
    --t-rim: var(--th-light-rim);
    --t-accent: var(--th-light-accent);
    --t-accent-2: var(--th-light-accent-2);
    --t-accent-tint: var(--th-light-accent-tint);
    --t-neg: var(--th-light-neg);
    --t-shadow: var(--th-light-shadow);
    --t-scrim-rgb: var(--th-light-scrim-rgb);
    --t-accent-rgb: var(--th-light-accent-rgb);
    --t-accent-soft: rgba(var(--th-light-accent-rgb), 0.14);
  }

  .pol-dark,
  .is-dark-scene {
    --t-bg: var(--th-dark-bg);
    --t-bg-2: var(--th-dark-bg-2);
    --t-ink: var(--th-dark-ink);
    --t-muted: var(--th-dark-muted);
    --t-card: var(--th-dark-card);
    --t-rim: var(--th-dark-rim);
    --t-accent: var(--th-dark-accent);
    --t-accent-2: var(--th-dark-accent-2);
    --t-accent-tint: var(--th-dark-accent-tint);
    --t-neg: var(--th-dark-neg);
    --t-shadow: var(--th-dark-shadow);
    --t-scrim-rgb: var(--th-dark-scrim-rgb);
    --t-accent-rgb: var(--th-dark-accent-rgb);
    --t-accent-soft: rgba(var(--th-dark-accent-rgb), 0.16);
  }

  /* 14 Tokenized Surface Textures (applied to #bg-light / #bg-dark / .koubo-scene) */
  .surf-clean {
    background-color: var(--t-bg) !important;
    background-image: radial-gradient(ellipse 64% 46% at 50% 0%, rgba(var(--t-accent-rgb), 0.045), transparent 68%) !important;
  }
  .surf-clean_hairline {
    background-color: var(--t-bg) !important;
    background-image:
      linear-gradient(to right, var(--t-rim) 1px, transparent 1px),
      linear-gradient(to bottom, var(--t-rim) 1px, transparent 1px) !important;
    background-size: 160px 160px !important;
  }
  .surf-soft_glow {
    background-color: var(--t-bg) !important;
    background-image:
      radial-gradient(ellipse 62% 48% at 50% 22%, rgba(var(--t-accent-rgb), 0.13), transparent 68%),
      radial-gradient(circle at 50% 52%, transparent 42%, rgba(0, 0, 0, 0.36) 100%) !important;
  }
  .surf-dot_grid {
    background-color: var(--t-bg) !important;
    background-image: radial-gradient(var(--t-rim) 1.4px, transparent 1.4px) !important;
    background-size: 28px 28px !important;
  }
  .surf-fine_grid {
    background-color: var(--t-bg) !important;
    background-image:
      linear-gradient(to right, var(--t-rim) 1px, transparent 1px),
      linear-gradient(to bottom, var(--t-rim) 1px, transparent 1px) !important;
    background-size: 40px 40px !important;
  }
  .surf-blueprint_grid {
    background-color: var(--t-bg) !important;
    background-image:
      linear-gradient(to right, rgba(var(--t-accent-rgb), 0.18) 1.5px, transparent 1.5px),
      linear-gradient(to bottom, rgba(var(--t-accent-rgb), 0.18) 1.5px, transparent 1.5px),
      linear-gradient(to right, rgba(var(--t-accent-rgb), 0.08) 1px, transparent 1px),
      linear-gradient(to bottom, rgba(var(--t-accent-rgb), 0.08) 1px, transparent 1px) !important;
    background-size: 160px 160px, 160px 160px, 32px 32px, 32px 32px !important;
  }
  .surf-paper_grain {
    background-color: var(--t-bg) !important;
    background-image:
      radial-gradient(ellipse 80% 70% at 50% 42%, transparent 48%, rgba(54, 38, 20, 0.10) 100%),
      repeating-linear-gradient(0deg, rgba(110, 92, 68, 0.04) 0px, rgba(110, 92, 68, 0.04) 1px, transparent 1px, transparent 4px),
      linear-gradient(180deg, var(--t-bg) 0%, var(--t-bg-2) 100%) !important;
  }
  .surf-paper_soft {
    background-color: var(--t-bg) !important;
    background-image:
      radial-gradient(ellipse 74% 62% at 24% 18%, rgba(var(--t-accent-rgb), 0.07), transparent 64%),
      linear-gradient(160deg, var(--t-bg) 0%, var(--t-bg-2) 100%) !important;
  }
  .surf-film_grain {
    background-color: var(--t-bg) !important;
    background-image:
      radial-gradient(ellipse 72% 58% at 50% 44%, rgba(var(--t-accent-rgb), 0.06), transparent 66%),
      radial-gradient(circle at 50% 50%, transparent 48%, rgba(0, 0, 0, 0.34) 100%),
      repeating-linear-gradient(90deg, rgba(255, 255, 255, 0.015) 0px, rgba(255, 255, 255, 0.015) 1px, transparent 1px, transparent 5px) !important;
  }
  .surf-halftone {
    background-color: var(--t-bg) !important;
    background-image:
      radial-gradient(rgba(var(--t-accent-rgb), 0.16) 1.5px, transparent 1.5px),
      radial-gradient(ellipse 68% 54% at 50% 50%, transparent 45%, rgba(0, 0, 0, 0.22) 100%) !important;
    background-size: 18px 18px, 100% 100% !important;
  }
  .surf-vignette_warm {
    background-color: var(--t-bg) !important;
    background-image:
      radial-gradient(ellipse 64% 52% at 50% 34%, rgba(var(--t-accent-rgb), 0.12), transparent 68%),
      radial-gradient(circle at 50% 50%, transparent 38%, rgba(0, 0, 0, 0.56) 100%),
      linear-gradient(180deg, var(--t-bg) 0%, var(--t-bg-2) 100%) !important;
  }
  .surf-deep_glow_grid {
    background-color: var(--t-bg) !important;
    background-image:
      radial-gradient(ellipse 56% 44% at 50% 24%, rgba(var(--t-accent-rgb), 0.17), transparent 66%),
      linear-gradient(to right, rgba(var(--t-accent-rgb), 0.08) 1px, transparent 1px),
      linear-gradient(to bottom, rgba(var(--t-accent-rgb), 0.08) 1px, transparent 1px) !important;
    background-size: 100% 100%, 48px 48px, 48px 48px !important;
  }
  .surf-soft_radial {
    background-color: var(--t-bg) !important;
    background-image:
      radial-gradient(circle at 84% 16%, rgba(var(--t-accent-rgb), 0.22), transparent 48%),
      radial-gradient(circle at 14% 86%, rgba(var(--t-accent-rgb), 0.16), transparent 52%),
      linear-gradient(160deg, var(--t-bg) 0%, var(--t-bg-2) 100%) !important;
  }
  .surf-editorial_lines {
    background-color: var(--t-bg) !important;
    background-image:
      repeating-linear-gradient(0deg, transparent 0px, transparent 71px, var(--t-rim) 71px, var(--t-rim) 72px) !important;
  }"""


def render_css_block() -> str:
    """Render the complete generated CSS token block for ``templates/stage.html``."""
    parts = [
        "  /* AUTO-GENERATED from src/koubo/themes.py — DO NOT EDIT BY HAND. Run scripts/gen_theme_tokens.py */",
    ]
    for idx, tid in enumerate(list_themes()):
        parts.append("  " + _render_theme_vars(tid, THEMES[tid], is_root=(idx == 0)))
    parts.append(_render_polarity_and_surface_css())
    return "\n\n".join(parts)


def render_js_tokens() -> str:
    """Render the generated JS token map for ``vibe/vibe_kit.js``."""
    payload: dict[str, Any] = {}
    for tid in list_themes():
        th = THEMES[tid]
        feel_name = str(th.get("motion_feel") or "snappy")
        payload[tid] = {
            "id": tid,
            "label": th["label"],
            "light": dict(th["light"]),
            "dark": dict(th["dark"]),
            "surface": dict(th["surface"]),
            "type": dict(th["type"]),
            "motion_feel": feel_name,
            "motion": dict(MOTION_FEELS.get(feel_name, MOTION_FEELS["snappy"])),
            "radius": dict(th["radius"]),
            "subtitle": th["subtitle"],
        }
    dumped = json.dumps(payload, ensure_ascii=False, indent=2)
    indented = "\n".join("  " + ln if ln.strip() else ln for ln in dumped.splitlines())
    return (
        "  // AUTO-GENERATED from src/koubo/themes.py — DO NOT EDIT BY HAND. Run scripts/gen_theme_tokens.py\n"
        f"  const TOKENS = {indented.lstrip()};"
    )
