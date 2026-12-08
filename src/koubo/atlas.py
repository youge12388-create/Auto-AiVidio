"""本地交互式「双引擎视觉参考图鉴看板（Visual Atlas）」生成器。

从仓库单一真源自动汇总生成完全离线可打开的单页交互 HTML（默认 ``output/visual_atlas.html``）：
1. 风格皮肤馆 & 交互式基因混搭实验室（内置 10 套 + 收藏/混搭自定义风格，亮/暗双极性 + 底纹 + WCAG）；
2. 白模动效馆（全量 64 套舞台原语默认以素白/素炭白模在真实 ``stage.html`` 剧场中循环播放，支持一键换肤）；
3. 专业运镜 · 光影 · 物理动效词典（MIT 开源 ``showheyohtaki/motion-prompt`` 全量 264 项中英双语 + Canvas 2D 循环动画）；
4. 200 年影像艺术史与当代视觉风格参考库（48+ 套含中英提示词与色卡）+ 创作者个人指纹档案看板。
"""

from __future__ import annotations

import json
import os
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import ROOT_DIR, STAGE_HTML_PATH
from .matcher import STAGE_EFFECT_CATALOG
from .primitives import PRIMITIVE_CAPABILITIES
from .schema import build_template_seed_data
from .themes import MOTION_FEELS, SURFACES, THEMES, contrast_ratio, render_css_block
from .visual_library import (
    list_creator_profiles,
    list_custom_styles,
    load_film_history_styles,
    load_motion_prompt_catalog,
)

DEFAULT_ATLAS_OUTPUT = ROOT_DIR / "output" / "visual_atlas.html"


def _build_atlas_dataset(out_path: Path) -> dict[str, Any]:
    # 1. 风格库（10 内置 + N 自定义）
    styles_list: list[dict[str, Any]] = []
    for tid, th in THEMES.items():
        lt, dk = th["light"], th["dark"]
        styles_list.append(
            {
                "id": tid,
                "label": th["label"],
                "base_aesthetic": tid,
                "is_custom": False,
                "origin": "builtin",
                "genre_refs": list(th.get("genre_refs") or []),
                "light": dict(lt),
                "dark": dict(dk),
                "surface": dict(th.get("surface") or {}),
                "type": dict(th.get("type") or {}),
                "motion_feel": th.get("motion_feel", "snappy"),
                "radius": dict(th.get("radius") or {"card": 16, "frame": 14, "pill": 999}),
                "subtitle": th.get("subtitle", "capsule_dark"),
                "notes": "内置双极性高定主题",
                "wcag": {
                    "light_accent": round(contrast_ratio(lt["accent"], lt["bg"]), 2),
                    "dark_accent": round(contrast_ratio(dk["accent"], dk["bg"]), 2),
                    "light_ink": round(contrast_ratio(lt["ink"], lt["bg"]), 2),
                    "dark_ink": round(contrast_ratio(dk["ink"], dk["bg"]), 2),
                },
            }
        )

    for cid, cth in list_custom_styles().items():
        lt, dk = cth["light"], cth["dark"]
        styles_list.append(
            {
                "id": cid,
                "label": cth.get("label") or cid,
                "base_aesthetic": cth.get("base_aesthetic") or "saas_violet",
                "is_custom": True,
                "origin": cth.get("origin") or "custom",
                "genre_refs": list(cth.get("genre_refs") or ["custom"]),
                "light": dict(lt),
                "dark": dict(dk),
                "surface": dict(cth.get("surface") or {"light": "clean", "dark": "soft_glow"}),
                "type": dict(cth.get("type") or {"display": "sans_cn", "body": "sans_cn", "numeric": "condensed", "mono": "mono"}),
                "motion_feel": cth.get("motion_feel", "snappy"),
                "radius": dict(cth.get("radius") or {"card": 16, "frame": 14, "pill": 999}),
                "subtitle": cth.get("subtitle", "capsule_dark"),
                "notes": cth.get("notes") or "私人收藏 / 混搭风格",
                "lineage": cth.get("lineage"),
                "wcag": cth.get("wcag")
                or {
                    "light_accent": round(contrast_ratio(lt["accent"], lt["bg"]), 2),
                    "dark_accent": round(contrast_ratio(dk["accent"], dk["bg"]), 2),
                },
            }
        )

    # 2. 全量 64 套白模动效原语（含可直接喂给 stage.html 实时播放的中文样板数据）
    cat_by_id = {item["id"]: item for item in STAGE_EFFECT_CATALOG}
    primitives_list: list[dict[str, Any]] = []
    for idx, (pid, card) in enumerate(PRIMITIVE_CAPABILITIES.items(), start=1):
        meta_item = cat_by_id.get(pid, {})
        title_cn = str(meta_item.get("title") or pid)
        category = str(meta_item.get("category") or "通用动效")
        short_cn = title_cn.split("（")[0].split("与")[0][:9]
        sample_said = f"{short_cn}，让画面抓人度提升 3.5 倍"
        try:
            seed_data = build_template_seed_data(
                pid,
                said=sample_said,
                start=0.0,
                end=4.2,
                layout_right=False,
                image_path=None,
                shot_idx=idx,
            )
        except Exception:
            seed_data = {"title": title_cn, "subtitle": sample_said}
        primitives_list.append(
            {
                "id": pid,
                "index": idx,
                "title": title_cn,
                "category": category,
                "semantics": list(card.get("semantics") or []),
                "needs": list(card.get("needs") or []),
                "domains": list(card.get("domains") or []),
                "aspects": card.get("aspects", "both"),
                "density": card.get("density", "medium"),
                "energy": card.get("energy", "low"),
                "media_role": card.get("media_role", "none"),
                "min_hold_s": card.get("min_hold_s", 2.0),
                "moves": list(card.get("moves") or []),
                "sfx": card.get("sfx", "wood_tap"),
                "seed_data": seed_data,
            }
        )

    # 3. 264 项 Motion Prompt 词典 & 200 年影像史风格库 & 创作者个人指纹
    mp_cat = load_motion_prompt_catalog()
    fh_cat = load_film_history_styles()
    profiles = list(list_creator_profiles().values())

    stage_rel = os.path.relpath(STAGE_HTML_PATH, out_path.parent).replace("\\", "/")

    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "stage_html_rel": stage_rel,
        "surfaces": list(SURFACES),
        "motion_feels": MOTION_FEELS,
        "styles": styles_list,
        "primitives": primitives_list,
        "motion_prompt": mp_cat,
        "film_history": fh_cat,
        "profiles": profiles,
    }


def _safe_json_for_script(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def generate_visual_atlas(
    out_path: str | Path | None = None,
    *,
    open_browser: bool = False,
) -> dict[str, Any]:
    """生成并输出离线可交互「双引擎视觉参考图鉴看板」HTML。"""
    target = Path(out_path).resolve() if out_path else DEFAULT_ATLAS_OUTPUT.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)

    dataset = _build_atlas_dataset(target)
    theme_css = render_css_block()
    data_json = _safe_json_for_script(dataset)

    html_doc = _HTML_TEMPLATE.replace("/* @@ATLAS_THEME_CSS@@ */", theme_css).replace(
        "/* @@ATLAS_DATA_JSON@@ */", data_json
    )
    target.write_text(html_doc, encoding="utf-8")

    if open_browser:
        try:
            webbrowser.open(target.as_uri())
        except Exception:
            pass

    return {
        "atlas_html": str(target),
        "styles_count": len(dataset["styles"]),
        "custom_styles_count": sum(1 for s in dataset["styles"] if s.get("is_custom")),
        "primitives_count": len(dataset["primitives"]),
        "motion_prompt_count": len((dataset["motion_prompt"] or {}).get("items") or []),
        "film_history_count": len((dataset["film_history"] or {}).get("styles") or []),
        "profiles_count": len(dataset["profiles"]),
    }


_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Auto-AiVidio · 双引擎视觉参考图鉴看板（风格 / 白模动效 / 运镜光影 / 影像史）</title>
<style>
/* @@ATLAS_THEME_CSS@@ */

:root {
  --ui-bg: #0f1117;
  --ui-bg-2: #161922;
  --ui-card: #1b1f2b;
  --ui-border: rgba(255, 255, 255, 0.10);
  --ui-ink: #f3f5fa;
  --ui-muted: #98a2b3;
  --ui-accent: #8b5cf6;
  --ui-accent-2: #38bdf8;
  --ui-good: #22c55e;
  --ui-warn: #f59e0b;
}

* { box-sizing: border-box; }
html, body {
  margin: 0;
  padding: 0;
  background: var(--ui-bg);
  color: var(--ui-ink);
  font-family: "PingFang SC", "Microsoft YaHei", -apple-system, BlinkMacSystemFont, sans-serif;
  line-height: 1.5;
  -webkit-font-smoothing: antialiased;
}

.topbar {
  position: sticky;
  top: 0;
  z-index: 40;
  backdrop-filter: blur(14px);
  background: rgba(15, 17, 23, 0.88);
  border-bottom: 1px solid var(--ui-border);
  padding: 14px 26px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
}

.brand-wrap {
  display: flex;
  align-items: center;
  gap: 12px;
}
.brand-dot {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: linear-gradient(135deg, #8b5cf6, #38bdf8);
  display: grid;
  place-items: center;
  font-weight: 900;
  font-size: 16px;
  color: #fff;
  box-shadow: 0 8px 24px rgba(139, 92, 246, 0.35);
}
.brand-title { font-size: 17px; font-weight: 800; letter-spacing: -0.01em; }
.brand-sub { font-size: 12px; color: var(--ui-muted); }

.nav-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.nav-tab {
  border: 1px solid var(--ui-border);
  background: rgba(255, 255, 255, 0.03);
  color: var(--ui-muted);
  padding: 8px 15px;
  border-radius: 999px;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
  transition: all .18s ease;
}
.nav-tab:hover { color: #fff; border-color: rgba(255, 255, 255, 0.22); }
.nav-tab.active {
  background: linear-gradient(135deg, rgba(139, 92, 246, 0.25), rgba(56, 189, 248, 0.20));
  border-color: rgba(167, 139, 250, 0.65);
  color: #fff;
}
.nav-badge {
  display: inline-block;
  margin-left: 6px;
  padding: 1px 7px;
  font-size: 11px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.10);
  color: #e2e8f0;
}

.main {
  max-width: 1480px;
  margin: 0 auto;
  padding: 22px 26px 64px;
}

.section { display: none; }
.section.active { display: block; }

.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 18px;
  padding: 14px 16px;
  border-radius: 14px;
  background: var(--ui-bg-2);
  border: 1px solid var(--ui-border);
}

.toolbar-group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.search-input {
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid var(--ui-border);
  color: #fff;
  padding: 8px 13px;
  border-radius: 10px;
  font-size: 13px;
  min-width: 230px;
  outline: none;
}
.search-input:focus { border-color: var(--ui-accent); }

.pill-btn {
  border: 1px solid var(--ui-border);
  background: rgba(255, 255, 255, 0.04);
  color: var(--ui-muted);
  padding: 6px 12px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: all .15s;
}
.pill-btn:hover { color: #fff; border-color: rgba(255,255,255,0.28); }
.pill-btn.active {
  background: rgba(139, 92, 246, 0.24);
  border-color: rgba(167, 139, 250, 0.72);
  color: #fff;
}
.pill-btn.primary {
  background: linear-gradient(135deg, #8b5cf6, #6366f1);
  border-color: transparent;
  color: #fff;
}

.grid-cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(310px, 1fr));
  gap: 16px;
}
.grid-cards.compact {
  grid-template-columns: repeat(auto-fill, minmax(275px, 1fr));
}

.card {
  background: var(--ui-card);
  border: 1px solid var(--ui-border);
  border-radius: 16px;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  transition: transform .16s ease, border-color .16s ease;
}
.card:hover {
  transform: translateY(-2px);
  border-color: rgba(167, 139, 250, 0.45);
}

.style-preview-box {
  height: 158px;
  padding: 16px;
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  border-bottom: 1px solid var(--ui-border);
  overflow: hidden;
}
.mini-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  width: fit-content;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.04em;
}
.mini-title {
  font-size: 18px;
  font-weight: 900;
  line-height: 1.25;
  letter-spacing: -0.02em;
}
.mini-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.mini-metric {
  font-size: 28px;
  font-weight: 900;
  line-height: 1;
}
.mini-pill {
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
}

.card-body {
  padding: 14px 15px 15px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  flex: 1;
}
.card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}
.card-title { font-size: 15px; font-weight: 800; color: #fff; }
.card-code {
  font-family: "JetBrains Mono", Consolas, monospace;
  font-size: 11px;
  color: #a5b4fc;
  background: rgba(99, 102, 241, 0.16);
  padding: 2px 7px;
  border-radius: 6px;
  white-space: nowrap;
}
.card-desc { font-size: 12.5px; color: var(--ui-muted); }

.swatches {
  display: flex;
  gap: 6px;
  align-items: center;
}
.swatch {
  width: 22px;
  height: 22px;
  border-radius: 6px;
  border: 1px solid rgba(255,255,255,0.22);
  cursor: pointer;
}
.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}
.tag {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.06);
  color: #cbd5e1;
}
.tag.good { background: rgba(34, 197, 94, 0.16); color: #86efac; }
.tag.bridge { background: rgba(56, 189, 248, 0.18); color: #7dd3fc; border: 1px solid rgba(56, 189, 248, 0.35); }
.tag.energy-high { background: rgba(244, 63, 94, 0.18); color: #fda4af; }
.tag.energy-mid { background: rgba(245, 158, 11, 0.18); color: #fcd34d; }

.card-actions {
  margin-top: auto;
  padding-top: 8px;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.btn-sm {
  border: 1px solid var(--ui-border);
  background: rgba(255, 255, 255, 0.05);
  color: #e2e8f0;
  padding: 6px 10px;
  border-radius: 8px;
  font-size: 11.5px;
  font-weight: 600;
  cursor: pointer;
}
.btn-sm:hover { background: rgba(139, 92, 246, 0.22); border-color: rgba(167, 139, 250, 0.55); }
.btn-sm.accent { background: rgba(139, 92, 246, 0.25); border-color: rgba(167, 139, 250, 0.65); color: #fff; }

/* Remix Lab */
.remix-panel {
  margin-top: 24px;
  padding: 18px 20px;
  border-radius: 16px;
  background: linear-gradient(180deg, rgba(139, 92, 246, 0.09), rgba(22, 25, 34, 0.92));
  border: 1px solid rgba(167, 139, 250, 0.28);
}
.remix-panel h3 { margin: 0 0 6px; font-size: 16px; }
.remix-checks { display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0; }
.remix-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border-radius: 999px;
  border: 1px solid var(--ui-border);
  background: rgba(255,255,255,0.04);
  font-size: 12.5px;
  cursor: pointer;
  user-select: none;
}
.remix-chip input { accent-color: #8b5cf6; }

/* Clay Live Stage Theater */
.theater {
  background: var(--ui-bg-2);
  border: 1px solid rgba(167, 139, 250, 0.35);
  border-radius: 18px;
  padding: 16px 18px;
  margin-bottom: 18px;
  display: grid;
  grid-template-columns: minmax(320px, 1.45fr) minmax(280px, 1fr);
  gap: 18px;
  align-items: start;
}
@media (max-width: 980px) {
  .theater { grid-template-columns: 1fr; }
}
.stage-viewport {
  position: relative;
  width: 100%;
  aspect-ratio: 16 / 9;
  border-radius: 12px;
  overflow: hidden;
  background: #0b0d12;
  border: 1px solid var(--ui-border);
}
.stage-iframe {
  position: absolute;
  top: 0;
  left: 0;
  width: 1920px;
  height: 1080px;
  border: 0;
  transform-origin: 0 0;
  background: #fff;
}
.theater-meta { display: flex; flex-direction: column; gap: 10px; }
.theater-title { font-size: 19px; font-weight: 900; }
.skin-bar { display: flex; flex-wrap: wrap; gap: 6px; }
.scrub-row { display: flex; align-items: center; gap: 10px; margin-top: 8px; }
.scrub-row input[type="range"] { flex: 1; accent-color: #8b5cf6; }

/* Motion Prompt Canvas Card */
.mp-canvas-wrap {
  height: 138px;
  background: #10131c;
  border-bottom: 1px solid var(--ui-border);
  position: relative;
}
.mp-canvas-wrap canvas {
  width: 100%;
  height: 100%;
  display: block;
}
.mp-id-pill {
  position: absolute;
  top: 8px;
  left: 10px;
  font-family: "JetBrains Mono", Consolas, monospace;
  font-size: 11px;
  font-weight: 800;
  padding: 2px 8px;
  border-radius: 6px;
  background: rgba(15, 17, 23, 0.78);
  color: #cbd5e1;
  border: 1px solid rgba(255,255,255,0.14);
}
.mp-bridge-pill {
  position: absolute;
  top: 8px;
  right: 10px;
  font-size: 10.5px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 6px;
  background: rgba(14, 165, 233, 0.25);
  color: #bae6fd;
  border: 1px solid rgba(56, 189, 248, 0.45);
}

.prompt-box {
  font-size: 12px;
  color: #dbeafe;
  background: rgba(15, 23, 42, 0.65);
  border: 1px solid rgba(148, 163, 184, 0.16);
  border-radius: 8px;
  padding: 8px 10px;
  line-height: 1.45;
}

.fh-banner {
  height: 76px;
  display: flex;
  border-bottom: 1px solid var(--ui-border);
  position: relative;
}
.fh-stripe { flex: 1; height: 100%; }
.fh-year {
  position: absolute;
  left: 10px;
  bottom: 8px;
  padding: 2px 9px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 800;
  background: rgba(10, 12, 18, 0.78);
  color: #fff;
  backdrop-filter: blur(6px);
}

.toast {
  position: fixed;
  right: 24px;
  bottom: 24px;
  z-index: 99;
  padding: 10px 16px;
  border-radius: 10px;
  background: rgba(20, 24, 36, 0.96);
  border: 1px solid rgba(167, 139, 250, 0.65);
  color: #fff;
  font-size: 13px;
  font-weight: 600;
  box-shadow: 0 12px 36px rgba(0, 0, 0, 0.45);
  opacity: 0;
  transform: translateY(10px);
  pointer-events: none;
  transition: all .2s ease;
}
.toast.show { opacity: 1; transform: translateY(0); }

.footer-note {
  margin-top: 32px;
  padding-top: 16px;
  border-top: 1px solid var(--ui-border);
  font-size: 12px;
  color: var(--ui-muted);
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px;
}
</style>
</head>
<body>

<header class="topbar">
  <div class="brand-wrap">
    <div class="brand-dot">AV</div>
    <div>
      <div class="brand-title">双引擎视觉参考图鉴看板 · Visual Atlas</div>
      <div class="brand-sub" id="atlas-meta-sub">正在载入真源数据...</div>
    </div>
  </div>
  <nav class="nav-tabs" id="nav-tabs">
    <button class="nav-tab active" data-tab="styles">风格皮肤 & 混搭 <span class="nav-badge" id="cnt-styles">0</span></button>
    <button class="nav-tab" data-tab="clay">白模动效馆 <span class="nav-badge" id="cnt-clay">0</span></button>
    <button class="nav-tab" data-tab="motion">运镜·光影·物理词典 <span class="nav-badge" id="cnt-motion">0</span></button>
    <button class="nav-tab" data-tab="history">影像艺术史 & 个人指纹 <span class="nav-badge" id="cnt-history">0</span></button>
  </nav>
</header>

<main class="main">
  <!-- TAB 1: 风格皮肤馆 & 混搭实验室 -->
  <section id="tab-styles" class="section active">
    <div class="toolbar">
      <div class="toolbar-group">
        <button class="pill-btn active" data-pol="light">亮底预览（Light）</button>
        <button class="pill-btn" data-pol="dark">暗底预览（Dark）</button>
        <button class="pill-btn" id="btn-only-custom">仅看我的收藏/混搭</button>
      </div>
      <div class="toolbar-group">
        <input class="search-input" id="search-styles" placeholder="搜风格名、题材、底纹（如 档案 / 蓝图 / 财经）" />
      </div>
    </div>
    <div class="grid-cards" id="styles-grid"></div>

    <div class="remix-panel">
      <h3>风格基因两两混搭实验室（Style Remix）</h3>
      <div class="card-desc">勾选 2–5 套你喜欢的基础风格，自动拆分「底色板 × 强调色 × 底纹材质 × 字体系 × 动效手感」交叉裂变出新皮肤，并实时核验 WCAG 对比度。</div>
      <div class="remix-checks" id="remix-checks"></div>
      <div class="toolbar-group">
        <button class="pill-btn primary" id="btn-run-remix">立即两两混搭裂变（生成 9 套）</button>
        <button class="pill-btn" id="btn-copy-remix-cmd">复制给 AI 批量预演指令</button>
      </div>
      <div class="grid-cards compact" id="remix-grid" style="margin-top:16px;"></div>
    </div>
  </section>

  <!-- TAB 2: 白模动效馆（64 套舞台原语实时循环播放 + 一键换肤） -->
  <section id="tab-clay" class="section">
    <div class="theater">
      <div>
        <div class="stage-viewport" id="stage-viewport">
          <iframe class="stage-iframe" id="stage-iframe" title="白模动效实时剧场"></iframe>
        </div>
        <div class="scrub-row">
          <button class="btn-sm accent" id="btn-play-toggle">暂停</button>
          <button class="btn-sm" id="btn-replay">重播</button>
          <input type="range" id="stage-scrub" min="0" max="4.2" step="0.02" value="1.2" />
          <span class="card-code" id="stage-time">1.20s</span>
        </div>
      </div>
      <div class="theater-meta">
        <div class="tags" id="theater-badges"></div>
        <div class="theater-title" id="theater-title">点击下方任意动效卡片即可白模播放</div>
        <div class="card-desc" id="theater-moves">先用素白/素炭「白模骨架」看清纯粹运动规律，再点下方皮肤按钮瞬间换穿任意视觉风格。</div>
        <div>
          <div class="card-desc" style="margin-bottom:6px;font-weight:700;color:#e2e8f0;">一键换穿皮肤（动作骨架不变 · 风格实时切换）：</div>
          <div class="skin-bar" id="clay-skin-bar"></div>
        </div>
        <div class="card-actions" style="padding-top:4px;">
          <button class="btn-sm accent" id="btn-copy-theater-prompt">复制当前白模 + 皮肤组合给 AI</button>
          <button class="btn-sm" id="btn-toggle-theater-pol">切换亮/暗场</button>
        </div>
      </div>
    </div>

    <div class="toolbar">
      <div class="toolbar-group" id="clay-energy-filters">
        <button class="pill-btn active" data-energy="all">全部能量</button>
        <button class="pill-btn" data-energy="low">克制低能</button>
        <button class="pill-btn" data-energy="mid">中能吸睛</button>
        <button class="pill-btn" data-energy="high">高能炸场</button>
        <button class="pill-btn" data-aspect="9:16" id="btn-clay-portrait">仅看 9:16 竖屏友好</button>
      </div>
      <div class="toolbar-group">
        <input class="search-input" id="search-clay" placeholder="搜原语中文名、英文ID或招式（如 翻牌 / 3D / 对比 / 钩子）" />
      </div>
    </div>
    <div class="grid-cards compact" id="clay-grid"></div>
  </section>

  <!-- TAB 3: 专业运镜 · 光影 · 物理动效词典 (264 项 Motion Prompt) -->
  <section id="tab-motion" class="section">
    <div class="toolbar">
      <div class="toolbar-group" id="mp-pack-filters"></div>
      <div class="toolbar-group">
        <button class="pill-btn" id="btn-mp-bridged">仅看已内置 2D/3D 引擎积木</button>
        <input class="search-input" id="search-mp" placeholder="搜编号(#032)、中文名或英文（如 滑动变焦 / 伦勃朗 / 过冲）" />
      </div>
    </div>
    <div class="grid-cards compact" id="mp-grid"></div>
  </section>

  <!-- TAB 4: 200 年影像艺术史 & 创作者个人指纹 -->
  <section id="tab-history" class="section">
    <div class="remix-panel" style="margin-top:0;margin-bottom:20px;">
      <h3>我的创作者个人指纹档案（Creator Fingerprint Profiles）</h3>
      <div class="card-desc">把你的专属主色、节奏基准、注意力动效增强档位（motion_boost）、IP 形象与收尾引导固化成档案，每次开新片一键挂载，保持“新鲜不撞脸 + 一眼认出是你”。</div>
      <div class="grid-cards compact" id="profiles-grid" style="margin-top:12px;"></div>
    </div>

    <div class="toolbar">
      <div class="toolbar-group" id="fh-era-filters"></div>
      <div class="toolbar-group">
        <input class="search-input" id="search-fh" placeholder="搜年代、流派、胶片或光学特效（如 1970 / 王家卫 / 蓝晒 / 移轴）" />
      </div>
    </div>
    <div class="grid-cards" id="fh-grid"></div>
  </section>

  <footer class="footer-note">
    <div>Auto-AiVidio 双引擎视觉参考图鉴 · 由仓库真源自动生成（完全离线可用）</div>
    <div>专业动效/运镜/打光词典整合自开源项目 showheyohtaki/motion-prompt（MIT License）</div>
  </footer>
</main>

<div class="toast" id="toast">已复制</div>

<script>
const ATLAS = /* @@ATLAS_DATA_JSON@@ */;

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.remove("show"), 1900);
}

function copyText(text, okMsg) {
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(() => showToast(okMsg || "已复制到剪贴板")).catch(() => fallbackCopy(text, okMsg));
  } else {
    fallbackCopy(text, okMsg);
  }
}
function fallbackCopy(text, okMsg) {
  const ta = document.createElement("textarea");
  ta.value = text;
  document.body.appendChild(ta);
  ta.select();
  try { document.execCommand("copy"); showToast(okMsg || "已复制到剪贴板"); } catch (e) {}
  document.body.removeChild(ta);
}

function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;" }[c]));
}

// ---------------------------------------------------------------------------
// Header & Tab Navigation
// ---------------------------------------------------------------------------
document.getElementById("atlas-meta-sub").textContent =
  `更新于 ${ATLAS.generated_at} · ${ATLAS.styles.length} 套双极性皮肤 · ${ATLAS.primitives.length} 套白模动效 · ${(ATLAS.motion_prompt.items || []).length} 项专业词典 · ${(ATLAS.film_history.styles || []).length} 套影像史风格`;
document.getElementById("cnt-styles").textContent = ATLAS.styles.length;
document.getElementById("cnt-clay").textContent = ATLAS.primitives.length;
document.getElementById("cnt-motion").textContent = (ATLAS.motion_prompt.items || []).length;
document.getElementById("cnt-history").textContent = (ATLAS.film_history.styles || []).length;

let activeTab = "styles";
document.querySelectorAll("#nav-tabs .nav-tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    activeTab = btn.dataset.tab;
    document.querySelectorAll("#nav-tabs .nav-tab").forEach((b) => b.classList.toggle("active", b === btn));
    document.querySelectorAll(".section").forEach((sec) => sec.classList.toggle("active", sec.id === "tab-" + activeTab));
    if (activeTab === "clay") {
      fitTheaterIframe();
      if (!clayInitialized) initClayTheater();
    }
  });
});

// ---------------------------------------------------------------------------
// TAB 1: Style Library & Interactive Remix Lab
// ---------------------------------------------------------------------------
let stylePol = "light";
let onlyCustomStyles = false;

function contrastRatioHex(h1, h2) {
  function lum(hx) {
    const s = String(hx || "#000000").replace("#", "");
    if (s.length !== 6) return 0.5;
    const rgb = [0, 2, 4].map((i) => parseInt(s.slice(i, i + 2), 16) / 255);
    const lin = rgb.map((v) => (v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4)));
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2];
  }
  const a = lum(h1), b = lum(h2);
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}

function buildStyleCardHTML(st, pol, extraBadge) {
  const pal = st[pol] || st.light;
  const surf = (st.surface && st.surface[pol]) || "clean";
  const cr = contrastRatioHex(pal.accent, pal.bg).toFixed(2);
  const aiPrompt = `请使用视觉风格「${st.label}」（${st.id}，优先${pol === "dark" ? "暗场" : "亮场"}，底纹 ${surf}，主强调色 ${pal.accent}，手感 ${st.motion_feel || "snappy"}）来包装本期视频。`;
  const cfgJson = JSON.stringify({ aesthetic: st.base_aesthetic || st.id, style_id: st.id, polarity: pol, surface: surf, accent: pal.accent, motion_feel: st.motion_feel }, null, 0);
  const sws = [st.light.bg, st.dark.bg, st.light.accent, st.dark.accent];
  const clsPol = pol === "dark" ? "pol-dark" : "pol-light";
  const previewStyle = `--t-bg:${pal.bg};--t-bg-2:${pal.bg_2};--t-ink:${pal.ink};--t-muted:${pal.muted};--t-card:${pal.card};--t-rim:${pal.rim};--t-accent:${pal.accent};--t-accent-tint:${pal.accent_tint};color:${pal.ink};background-color:${pal.bg};`;

  return `
    <div class="card">
      <div class="style-preview-box ${clsPol} surf-${esc(surf)}" style="${esc(previewStyle)}">
        <div class="mini-eyebrow" style="background:${esc(pal.accent_tint)};color:${esc(pal.accent)};border:1px solid ${esc(pal.rim)};">
          ● ${esc(st.label)} · ${esc(surf)}
        </div>
        <div class="mini-title" style="color:${esc(pal.ink)};">决定质感的不是模板，是<span style="color:${esc(pal.accent)};">审美资产</span></div>
        <div class="mini-row">
          <div class="mini-metric" style="color:${esc(pal.accent)};">3.5×</div>
          <div class="mini-pill" style="background:${esc(pal.card)};color:${esc(pal.ink)};border:1px solid ${esc(pal.rim)};">手感: ${esc(st.motion_feel || "snappy")}</div>
        </div>
      </div>
      <div class="card-body">
        <div class="card-head">
          <div class="card-title">${esc(st.label)}</div>
          <span class="card-code">${esc(st.id)}</span>
        </div>
        <div class="card-desc">${esc(st.notes || "")}</div>
        <div class="swatches">
          ${sws.map((c) => `<span class="swatch" style="background:${esc(c)}" title="点击复制 ${esc(c)}" onclick="copyText('${esc(c)}','已复制色值 ${esc(c)}')"></span>`).join("")}
          <span class="tag ${Number(cr) >= 4.5 ? "good" : "energy-mid"}">WCAG ${cr}</span>
          ${st.is_custom ? `<span class="tag bridge">私人库</span>` : ""}
          ${extraBadge ? `<span class="tag bridge">${esc(extraBadge)}</span>` : ""}
        </div>
        <div class="tags">
          ${(st.genre_refs || []).slice(0, 4).map((g) => `<span class="tag">${esc(g)}</span>`).join("")}
        </div>
        <div class="card-actions">
          <button class="btn-sm accent" data-copy="${esc(aiPrompt)}">复制给 AI 指令</button>
          <button class="btn-sm" data-copy="${esc(cfgJson)}">复制配置 JSON</button>
        </div>
      </div>
    </div>`;
}

function renderStylesGrid() {
  const q = (document.getElementById("search-styles").value || "").trim().toLowerCase();
  const list = ATLAS.styles.filter((st) => {
    if (onlyCustomStyles && !st.is_custom) return false;
    if (!q) return true;
    const hay = `${st.id} ${st.label} ${st.notes} ${(st.genre_refs || []).join(" ")} ${st.surface.light} ${st.surface.dark}`.toLowerCase();
    return hay.includes(q);
  });
  const grid = document.getElementById("styles-grid");
  grid.innerHTML = list.length
    ? list.map((st) => buildStyleCardHTML(st, stylePol)).join("")
    : `<div class="card-desc" style="padding:18px;">暂无匹配风格（可用对标截图一键收藏入库，或在下方混搭裂变）。</div>`;
}

document.querySelectorAll("#tab-styles [data-pol]").forEach((btn) => {
  btn.addEventListener("click", () => {
    stylePol = btn.dataset.pol;
    document.querySelectorAll("#tab-styles [data-pol]").forEach((b) => b.classList.toggle("active", b === btn));
    renderStylesGrid();
    if (lastRemixed.length) renderRemixGrid();
  });
});
document.getElementById("btn-only-custom").addEventListener("click", (e) => {
  onlyCustomStyles = !onlyCustomStyles;
  e.target.classList.toggle("active", onlyCustomStyles);
  renderStylesGrid();
});
document.getElementById("search-styles").addEventListener("input", renderStylesGrid);

// Remix Lab
const remixChecksEl = document.getElementById("remix-checks");
const defaultSelectedRemix = new Set(["saas_violet", "archival_paper", "midnight_blueprint", "editorial_mono"]);
remixChecksEl.innerHTML = ATLAS.styles.map((st) => `
  <label class="remix-chip">
    <input type="checkbox" value="${esc(st.id)}" ${defaultSelectedRemix.has(st.id) ? "checked" : ""} />
    <span>${esc(st.label)}</span>
  </label>`).join("");

let lastRemixed = [];
function runClientRemix() {
  const checked = Array.from(remixChecksEl.querySelectorAll("input:checked")).map((i) => i.value);
  const src = ATLAS.styles.filter((s) => checked.includes(s.id));
  if (src.length < 2) {
    showToast("请至少勾选 2 套基础风格再混搭");
    return;
  }
  const out = [];
  for (let i = 0; i < src.length && out.length < 9; i++) {
    for (let j = 0; j < src.length && out.length < 9; j++) {
      if (i === j) continue;
      const bg = src[i], acc = src[j], sf = src[(i + j + 1) % src.length];
      const item = {
        id: `mix_${bg.id.slice(0, 6)}_${acc.id.slice(0, 6)}`,
        base_aesthetic: bg.base_aesthetic || bg.id,
        label: `${bg.label.slice(0, 4)}底 × ${acc.label.slice(0, 4)}色`,
        is_custom: true,
        genre_refs: ["混搭裂变", sf.surface[stylePol] || "clean"],
        light: { ...bg.light, accent: acc.light.accent, accent_2: acc.light.accent_2, accent_tint: acc.light.accent_tint },
        dark: { ...bg.dark, accent: acc.dark.accent, accent_2: acc.dark.accent_2, accent_tint: acc.dark.accent_tint },
        surface: { ...sf.surface },
        type: { ...acc.type },
        motion_feel: acc.motion_feel,
        notes: `画布:${bg.id} × 强调色:${acc.id} × 底纹:${sf.surface.light}/${sf.surface.dark}`,
      };
      out.push(item);
    }
  }
  lastRemixed = out;
  renderRemixGrid();
}
function renderRemixGrid() {
  document.getElementById("remix-grid").innerHTML = lastRemixed.map((r) => buildStyleCardHTML(r, stylePol, "基因混搭")).join("");
}
document.getElementById("btn-run-remix").addEventListener("click", runClientRemix);
document.getElementById("btn-copy-remix-cmd").addEventListener("click", () => {
  const checked = Array.from(remixChecksEl.querySelectorAll("input:checked")).map((i) => i.value);
  const txt = `请帮我把这几套基础风格（${checked.join("、")}）两两混搭裂变，并用当前视频画面生成对比预演图让我挑一款。`;
  copyText(txt, "已复制混搭指令，直接发给 AI 即可");
});
renderStylesGrid();
runClientRemix();

// ---------------------------------------------------------------------------
// TAB 2: White-Model Clay Motion Gallery (64 Primitives Live Playback)
// ---------------------------------------------------------------------------
let clayInitialized = false;
let currentPrim = ATLAS.primitives[0] || null;
let currentClaySkin = "clay_light";
let theaterPol = "light";
let theaterPlaying = true;
let theaterTime = 1.2;
let theaterLastTs = 0;
let clayEnergyFilter = "all";
let clayPortraitOnly = false;

const stageIframe = document.getElementById("stage-iframe");
const stageScrub = document.getElementById("stage-scrub");
const stageTimeEl = document.getElementById("stage-time");

function fitTheaterIframe() {
  const vp = document.getElementById("stage-viewport");
  if (!vp) return;
  const scale = vp.clientWidth / 1920;
  stageIframe.style.transform = `scale(${scale.toFixed(5)})`;
}
window.addEventListener("resize", fitTheaterIframe);

function buildPreviewStoryboard(prim, skinId, pol) {
  const isClay = skinId === "clay_light" || skinId === "clay_dark";
  const stObj = ATLAS.styles.find((s) => s.id === skinId);
  const aes = isClay ? "gallery_white" : (stObj ? (stObj.base_aesthetic || stObj.id) : "saas_violet");
  const effectivePol = skinId === "clay_dark" ? "dark" : (skinId === "clay_light" ? "light" : pol);
  const meta = {
    width: 1920,
    height: 1080,
    aspect: "16:9",
    fps: 30,
    aesthetic: aes,
    brand: isClay ? "CLAY · 白模动作骨架" : (stObj ? stObj.label : aes),
    chrome: "default",
  };
  if (isClay) {
    meta.clay_mode = skinId === "clay_dark" ? "dark" : "light";
  } else if (stObj && stObj.is_custom) {
    meta.theme_overrides = {
      light: stObj.light,
      dark: stObj.dark,
      surface: stObj.surface,
      type: stObj.type,
      motion_feel: stObj.motion_feel,
      radius: stObj.radius,
    };
  }
  return {
    meta,
    chapters: [{ name: prim.title, start: 0.0 }],
    scenes: [
      {
        start: 0.0,
        end: 4.2,
        theme: effectivePol,
        template: prim.id,
        data: prim.seed_data || {},
      },
    ],
  };
}

function pushTheaterStoryboard(resetT) {
  if (!currentPrim || !stageIframe.contentWindow) return;
  const sb = buildPreviewStoryboard(currentPrim, currentClaySkin, theaterPol);
  stageIframe.contentWindow.postMessage({ type: "koubo:load", storyboard: sb }, "*");
  if (resetT) theaterTime = 0.05;
  stageIframe.contentWindow.postMessage({ type: "koubo:renderAt", t: theaterTime }, "*");

  document.getElementById("theater-title").textContent = `${currentPrim.title}（${currentPrim.id}）`;
  document.getElementById("theater-moves").textContent =
    `核心动作招式：${(currentPrim.moves || []).join(" / ") || "标准舞台动效"} · 建议最短停留 ${currentPrim.min_hold_s}s · 推荐配音槽 ${currentPrim.sfx}`;
  document.getElementById("theater-badges").innerHTML =
    `<span class="tag bridge">${esc(currentPrim.category)}</span>` +
    `<span class="tag energy-${esc(currentPrim.energy)}">能量: ${esc(currentPrim.energy)}</span>` +
    `<span class="tag">画幅: ${esc(currentPrim.aspects)}</span>` +
    (currentPrim.semantics || []).slice(0, 3).map((s) => `<span class="tag">${esc(s)}</span>`).join("");
}

function renderClaySkinBar() {
  const skins = [
    { id: "clay_light", label: "素白白模" },
    { id: "clay_dark", label: "素炭白模" },
    ...ATLAS.styles.map((s) => ({ id: s.id, label: s.label })),
  ];
  document.getElementById("clay-skin-bar").innerHTML = skins.map((sk) =>
    `<button class="pill-btn ${sk.id === currentClaySkin ? "active" : ""}" data-skin="${esc(sk.id)}">${esc(sk.label)}</button>`
  ).join("");
  document.querySelectorAll("#clay-skin-bar [data-skin]").forEach((btn) => {
    btn.addEventListener("click", () => {
      currentClaySkin = btn.dataset.skin;
      renderClaySkinBar();
      pushTheaterStoryboard(false);
    });
  });
}

function initClayTheater() {
  clayInitialized = true;
  renderClaySkinBar();
  stageIframe.src = ATLAS.stage_html_rel;
  stageIframe.addEventListener("load", () => {
    fitTheaterIframe();
    pushTheaterStoryboard(true);
  });
  function tick(ts) {
    if (activeTab === "clay" && theaterPlaying && stageIframe.contentWindow) {
      if (theaterLastTs > 0) {
        const dt = Math.min(0.08, (ts - theaterLastTs) / 1000);
        theaterTime += dt;
        if (theaterTime > 4.2) theaterTime = 0.0;
        stageScrub.value = theaterTime.toFixed(2);
        stageTimeEl.textContent = theaterTime.toFixed(2) + "s";
        stageIframe.contentWindow.postMessage({ type: "koubo:renderAt", t: theaterTime }, "*");
      }
      theaterLastTs = ts;
    } else {
      theaterLastTs = ts;
    }
    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
}

document.getElementById("btn-play-toggle").addEventListener("click", (e) => {
  theaterPlaying = !theaterPlaying;
  e.target.textContent = theaterPlaying ? "暂停" : "播放";
});
document.getElementById("btn-replay").addEventListener("click", () => {
  theaterTime = 0.0;
  theaterPlaying = true;
  document.getElementById("btn-play-toggle").textContent = "暂停";
  pushTheaterStoryboard(true);
});
stageScrub.addEventListener("input", () => {
  theaterPlaying = false;
  document.getElementById("btn-play-toggle").textContent = "播放";
  theaterTime = Number(stageScrub.value);
  stageTimeEl.textContent = theaterTime.toFixed(2) + "s";
  if (stageIframe.contentWindow) {
    stageIframe.contentWindow.postMessage({ type: "koubo:renderAt", t: theaterTime }, "*");
  }
});
document.getElementById("btn-toggle-theater-pol").addEventListener("click", () => {
  if (currentClaySkin === "clay_light") currentClaySkin = "clay_dark";
  else if (currentClaySkin === "clay_dark") currentClaySkin = "clay_light";
  else theaterPol = theaterPol === "light" ? "dark" : "light";
  renderClaySkinBar();
  pushTheaterStoryboard(false);
});
document.getElementById("btn-copy-theater-prompt").addEventListener("click", () => {
  if (!currentPrim) return;
  const skinName = currentClaySkin.startsWith("clay_") ? "当前项目主风格" : currentClaySkin;
  copyText(`这一幕请使用「${currentPrim.title}」（${currentPrim.id}）的动作骨架，套用「${skinName}」视觉皮肤来呈现。`, "已复制白模+皮肤组合指令");
});

function renderClayGrid() {
  const q = (document.getElementById("search-clay").value || "").trim().toLowerCase();
  const list = ATLAS.primitives.filter((p) => {
    if (clayEnergyFilter !== "all" && p.energy !== clayEnergyFilter) return false;
    if (clayPortraitOnly && p.aspects !== "both" && p.aspects !== "9:16") return false;
    if (!q) return true;
    const hay = `${p.id} ${p.title} ${p.category} ${(p.moves || []).join(" ")} ${(p.semantics || []).join(" ")} ${(p.domains || []).join(" ")}`.toLowerCase();
    return hay.includes(q);
  });
  document.getElementById("clay-grid").innerHTML = list.map((p) => {
    const promptTxt = `这一幕请用动效骨架「${p.title}」（${p.id}，招式：${(p.moves || []).join(" / ")}），保留我当前的配色和风格皮肤。`;
    return `
      <div class="card">
        <div class="card-body">
          <div class="card-head">
            <div class="card-title">${esc(p.title)}</div>
            <span class="card-code">${esc(p.id)}</span>
          </div>
          <div class="tags">
            <span class="tag">${esc(p.category)}</span>
            <span class="tag energy-${esc(p.energy)}">能量:${esc(p.energy)}</span>
            <span class="tag">${esc(p.aspects)}</span>
            <span class="tag">≥${p.min_hold_s}s</span>
          </div>
          <div class="card-desc">${esc((p.moves || []).join(" · ") || "通用动态结构组件")}</div>
          <div class="card-actions">
            <button class="btn-sm accent" data-play-prim="${esc(p.id)}">▶ 剧场播放</button>
            <button class="btn-sm" data-copy="${esc(promptTxt)}">复制给 AI</button>
          </div>
        </div>
      </div>`;
  }).join("");
  document.querySelectorAll("[data-play-prim]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const found = ATLAS.primitives.find((p) => p.id === btn.dataset.playPrim);
      if (!found) return;
      currentPrim = found;
      if (!clayInitialized) initClayTheater();
      else pushTheaterStoryboard(true);
      document.getElementById("tab-clay").scrollIntoView({ behavior: "smooth", block: "start" });
    });
  });
}
document.querySelectorAll("#clay-energy-filters [data-energy]").forEach((btn) => {
  btn.addEventListener("click", () => {
    clayEnergyFilter = btn.dataset.energy;
    document.querySelectorAll("#clay-energy-filters [data-energy]").forEach((b) => b.classList.toggle("active", b === btn));
    renderClayGrid();
  });
});
document.getElementById("btn-clay-portrait").addEventListener("click", (e) => {
  clayPortraitOnly = !clayPortraitOnly;
  e.target.classList.toggle("active", clayPortraitOnly);
  renderClayGrid();
});
document.getElementById("search-clay").addEventListener("input", renderClayGrid);
renderClayGrid();

// ---------------------------------------------------------------------------
// TAB 3: Motion Prompt 264 Dictionary + Live Canvas 2D Loop Demos
// ---------------------------------------------------------------------------
let mpPackFilter = "all";
let mpBridgedOnly = false;
const mpPacks = (ATLAS.motion_prompt && ATLAS.motion_prompt.packs) || [];
const mpItems = (ATLAS.motion_prompt && ATLAS.motion_prompt.items) || [];

const mpPackBar = document.getElementById("mp-pack-filters");
mpPackBar.innerHTML =
  `<button class="pill-btn active" data-pack="all">全部 (${mpItems.length})</button>` +
  mpPacks.map((p) => `<button class="pill-btn" data-pack="${esc(p.pack)}">${esc(p.title_zh)}</button>`).join("");
mpPackBar.querySelectorAll("[data-pack]").forEach((btn) => {
  btn.addEventListener("click", () => {
    mpPackFilter = btn.dataset.pack;
    mpPackBar.querySelectorAll("[data-pack]").forEach((b) => b.classList.toggle("active", b === btn));
    renderMotionPromptGrid();
  });
});
document.getElementById("btn-mp-bridged").addEventListener("click", (e) => {
  mpBridgedOnly = !mpBridgedOnly;
  e.target.classList.toggle("active", mpBridgedOnly);
  renderMotionPromptGrid();
});
document.getElementById("search-mp").addEventListener("input", renderMotionPromptGrid);

// Lightweight white-model Canvas 2D animation renderer for 264 terms
function drawMotionDemo(ctx, w, h, item, sec) {
  ctx.clearRect(0, 0, w, h);
  // Subtle blueprint grid
  ctx.strokeStyle = "rgba(255,255,255,0.045)";
  ctx.lineWidth = 1;
  for (let x = 24; x < w; x += 24) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke(); }
  for (let y = 24; y < h; y += 24) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke(); }

  const slug = String(item.slug || "").toLowerCase();
  const pack = String(item.pack || "").toLowerCase();
  const dur = 2.4;
  const u = (sec % dur) / dur;
  const e = u < 0.5 ? 4*u*u*u : 1 - Math.pow(-2*u + 2, 3)/2;
  const cx = w * 0.5, cy = h * 0.54;

  function roundBox(x, y, bw, bh, r, fill, stroke) {
    ctx.beginPath();
    ctx.roundRect(x - bw/2, y - bh/2, bw, bh, r || 8);
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = 1.6; ctx.stroke(); }
  }

  ctx.save();
  if (pack.startsWith("camera")) {
    // Frame viewfinder + subject box to make camera movement unmistakable
    let ox = 0, oy = 0, sc = 1, rot = 0, bgSc = 1;
    if (slug.includes("pan") || slug.includes("whip")) ox = Math.sin(u * Math.PI * 2) * 44;
    else if (slug.includes("tilt") || slug.includes("crane")) oy = Math.sin(u * Math.PI * 2) * 26;
    else if (slug.includes("dolly-zoom") || slug.includes("vertigo")) { sc = 1.0; bgSc = 0.72 + 0.58 * Math.sin(u * Math.PI); }
    else if (slug.includes("dolly-out") || slug.includes("zoom-out")) sc = 1.32 - 0.52 * e;
    else if (slug.includes("dolly") || slug.includes("zoom") || slug.includes("push")) sc = 0.78 + 0.52 * e;
    else if (slug.includes("orbit") || slug.includes("arc")) { ox = Math.sin(u * Math.PI * 2) * 34; sc = 0.92 + 0.16 * Math.cos(u * Math.PI * 2); }
    else if (slug.includes("dutch")) rot = Math.sin(u * Math.PI) * 0.24;
    else if (slug.includes("handheld")) { ox = Math.sin(sec * 5.2) * 5; oy = Math.cos(sec * 4.1) * 4; rot = Math.sin(sec * 3.7) * 0.03; }
    else if (slug.includes("rack-focus")) { sc = 1.0; }
    else { ox = Math.sin(u * Math.PI * 2) * 22; sc = 0.9 + 0.2 * Math.sin(u * Math.PI); }

    ctx.translate(cx, cy);
    ctx.rotate(rot);
    // Background depth frame
    ctx.save();
    ctx.scale(bgSc, bgSc);
    roundBox(ox * 0.45, oy * 0.45, 168, 84, 10, "rgba(148,163,184,0.08)", "rgba(148,163,184,0.28)");
    ctx.restore();
    // Subject clay block
    ctx.save();
    ctx.scale(sc, sc);
    const blurAlpha = slug.includes("rack-focus") ? (0.35 + 0.65 * Math.sin(u * Math.PI)) : 1.0;
    roundBox(ox, oy, 54, 54, 10, `rgba(226,232,240,${(0.92 * blurAlpha).toFixed(2)})`, "#38bdf8");
    ctx.restore();
    // Camera crop corner guides
    ctx.strokeStyle = "rgba(56,189,248,0.65)";
    ctx.lineWidth = 1.5;
    const fw = 92, fh = 48;
    [[-1,-1],[1,-1],[-1,1],[1,1]].forEach(([sx, sy]) => {
      ctx.beginPath();
      ctx.moveTo(sx*fw, sy*(fh-10)); ctx.lineTo(sx*fw, sy*fh); ctx.lineTo(sx*(fw-12), sy*fh);
      ctx.stroke();
    });
  } else if (pack === "photo") {
    // Light cone + clay sphere/card illustrating lighting & optics
    const ang = slug.includes("back") || slug.includes("rim") ? -Math.PI * 0.5 : (slug.includes("split") ? 0 : -0.7 + 0.35 * Math.sin(u * Math.PI * 2));
    const lx = cx + Math.cos(ang) * 76, ly = cy + Math.sin(ang) * 44;
    const grad = ctx.createRadialGradient(lx, ly, 4, cx, cy, 98);
    if (slug.includes("golden")) { grad.addColorStop(0, "rgba(251,191,36,0.65)"); grad.addColorStop(1, "rgba(251,191,36,0)"); }
    else if (slug.includes("blue")) { grad.addColorStop(0, "rgba(56,189,248,0.65)"); grad.addColorStop(1, "rgba(56,189,248,0)"); }
    else { grad.addColorStop(0, "rgba(248,250,252,0.58)"); grad.addColorStop(1, "rgba(139,92,246,0)"); }
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);
    if (slug.includes("chromatic")) {
      roundBox(cx - 4, cy, 52, 52, 26, "rgba(244,63,94,0.45)");
      roundBox(cx + 4, cy, 52, 52, 26, "rgba(56,189,248,0.45)");
    }
    const sphereG = ctx.createRadialGradient(cx + Math.cos(ang)*14, cy + Math.sin(ang)*14, 4, cx, cy, 32);
    sphereG.addColorStop(0, "#ffffff");
    sphereG.addColorStop(0.55, "#94a3b8");
    sphereG.addColorStop(1, "#1e293b");
    ctx.beginPath(); ctx.arc(cx, cy, 27, 0, Math.PI * 2); ctx.fillStyle = sphereG; ctx.fill();
    if (slug.includes("rim") || slug.includes("back")) {
      ctx.strokeStyle = "#38bdf8"; ctx.lineWidth = 2.6; ctx.stroke();
    }
  } else if (pack === "diagram") {
    // Animated chart / node diagram
    const bars = [0.42, 0.78, 0.56, 0.94];
    bars.forEach((bv, idx) => {
      const p = Math.max(0, Math.min(1, (u - idx * 0.1) * 2.2));
      const bh = 68 * bv * (1 - Math.pow(1 - p, 3));
      ctx.fillStyle = idx === 3 ? "#8b5cf6" : "#cbd5e1";
      ctx.fillRect(cx - 66 + idx * 36, cy + 36 - bh, 24, bh);
    });
  } else if (pack === "artstyle") {
    // Rotating geometric swatch emblem
    const hues = [260, 198, 345, 38];
    hues.forEach((hue, i) => {
      const a = (i / 4) * Math.PI * 2 + u * Math.PI * 2 * 0.5;
      roundBox(cx + Math.cos(a) * 26, cy + Math.sin(a) * 16, 36, 36, 9, `hsla(${hue},75%,62%,0.78)`);
    });
  } else {
    // Motion / UI / LP clay skeleton animations
    if (slug.includes("stagger") || slug.includes("cascade")) {
      for (let i = 0; i < 4; i++) {
        const p = Math.max(0, Math.min(1, (u - i * 0.11) * 2.4));
        const ease = 1 - Math.pow(1 - p, 3);
        roundBox(cx - 66 + i * 44, cy + (1 - ease) * 26, 30, 44, 7, `rgba(226,232,240,${(0.2 + 0.78*ease).toFixed(2)})`, "#8b5cf6");
      }
    } else if (slug.includes("burst") || slug.includes("confetti")) {
      for (let i = 0; i < 10; i++) {
        const a = (i / 10) * Math.PI * 2;
        const r1 = 10 + e * 38, r2 = 18 + e * 48;
        ctx.strokeStyle = `rgba(167,139,250,${(1 - u).toFixed(2)})`;
        ctx.lineWidth = 2.4;
        ctx.beginPath(); ctx.moveTo(cx + Math.cos(a)*r1, cy + Math.sin(a)*r1); ctx.lineTo(cx + Math.cos(a)*r2, cy + Math.sin(a)*r2); ctx.stroke();
      }
      roundBox(cx, cy, 26 * (0.6 + 0.5 * Math.sin(u * Math.PI)), 26 * (0.6 + 0.5 * Math.sin(u * Math.PI)), 13, "#f8fafc");
    } else if (slug.includes("line-draw") || slug.includes("path")) {
      ctx.strokeStyle = "#38bdf8"; ctx.lineWidth = 3; ctx.beginPath();
      const steps = Math.max(2, Math.floor(e * 36));
      for (let i = 0; i <= steps; i++) {
        const px = cx - 78 + (i / 36) * 156;
        const py = cy + Math.sin(i * 0.35) * 24;
        if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      }
      ctx.stroke();
    } else if (slug.includes("count") || slug.includes("typewriter")) {
      ctx.fillStyle = "#f8fafc";
      ctx.font = "800 32px 'JetBrains Mono', Consolas, monospace";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      const val = slug.includes("count") ? Math.round(e * 1280).toLocaleString() : "MOTION_UI".slice(0, Math.max(1, Math.floor(u * 10)));
      ctx.fillText(val, cx, cy);
    } else if (slug.includes("squash") || slug.includes("bounce")) {
      const yOff = -Math.abs(Math.sin(u * Math.PI * 2)) * 38;
      const hit = Math.max(0, 1 - Math.abs(yOff) / 10);
      roundBox(cx, cy + 16 + yOff, 40 * (1 + 0.25 * hit), 40 * (1 - 0.22 * hit), 20, "#e2e8f0", "#8b5cf6");
    } else if (slug.includes("anticipation")) {
      const p = u < 0.25 ? -0.18 * Math.sin((u / 0.25) * Math.PI) : 1 - Math.pow(1 - (u - 0.25) / 0.75, 3);
      roundBox(cx - 56 + p * 112, cy, 42, 42, 10, "#e2e8f0", "#8b5cf6");
    } else if (slug.includes("wiggle") || slug.includes("shake")) {
      const wx = Math.sin(sec * 18) * 10, wy = Math.cos(sec * 23) * 5;
      roundBox(cx + wx, cy + wy, 56, 38, 10, "#e2e8f0", "#f59e0b");
    } else if (slug.includes("mask")) {
      ctx.save();
      ctx.beginPath(); ctx.rect(cx - 70, cy - 22, 140, 44); ctx.clip();
      roundBox(cx, cy + (1 - e) * 48, 128, 34, 8, "#e2e8f0", "#8b5cf6");
      ctx.restore();
      ctx.strokeStyle = "rgba(139,92,246,0.5)"; ctx.setLineDash([4,4]); ctx.strokeRect(cx - 70, cy - 22, 140, 44);
    } else if (slug.includes("flip") || slug.includes("3d")) {
      const sx = Math.cos(u * Math.PI * 2);
      roundBox(cx, cy, Math.max(4, Math.abs(sx) * 74), 52, 10, sx >= 0 ? "#e2e8f0" : "#8b5cf6", "#38bdf8");
    } else {
      // Overshoot / pop-in / general clay motion
      const sp = 1 - Math.exp(-6.5 * u * 1.8) * Math.cos(14 * u * 1.8);
      const sc = 0.25 + 0.78 * sp;
      roundBox(cx, cy, 60 * sc, 44 * sc, 10, "#e2e8f0", "#8b5cf6");
    }
  }
  ctx.restore();
}

const visibleCanvases = new Map();
const mpObserver = new IntersectionObserver((entries) => {
  entries.forEach((en) => {
    const cv = en.target;
    if (en.isIntersecting) {
      const it = mpItems.find((x) => x.id === cv.dataset.mpid);
      if (it) visibleCanvases.set(cv, it);
    } else {
      visibleCanvases.delete(cv);
    }
  });
}, { threshold: 0.05 });

function mpAnimLoop(ts) {
  if (activeTab === "motion" && visibleCanvases.size > 0) {
    const sec = ts / 1000;
    visibleCanvases.forEach((item, cv) => {
      const ctx = cv.getContext("2d");
      if (ctx) drawMotionDemo(ctx, cv.width, cv.height, item, sec);
    });
  }
  requestAnimationFrame(mpAnimLoop);
}
requestAnimationFrame(mpAnimLoop);

function renderMotionPromptGrid() {
  visibleCanvases.clear();
  const q = (document.getElementById("search-mp").value || "").trim().toLowerCase();
  const list = mpItems.filter((it) => {
    if (mpPackFilter !== "all" && it.pack !== mpPackFilter) return false;
    if (mpBridgedOnly && !it.engine_bridge) return false;
    if (!q) return true;
    const hay = `${it.id} ${it.slug} ${it.pack} ${it.category_zh} ${it.name_zh} ${it.name_en} ${it.meaning_zh} ${it.prompt_zh}`.toLowerCase();
    return hay.includes(q);
  });
  const grid = document.getElementById("mp-grid");
  grid.innerHTML = list.map((it) => {
    const br = it.engine_bridge;
    const fullCopy = `请使用 ${it.id}「${it.name_zh} / ${it.name_en}」：${it.prompt_zh || it.meaning_zh}` + (br ? `（优先调用内置积木：${br.api}）` : "");
    return `
      <div class="card">
        <div class="mp-canvas-wrap">
          <canvas width="300" height="138" data-mpid="${esc(it.id)}"></canvas>
          <span class="mp-id-pill">${esc(it.id)} · ${esc(it.pack)}</span>
          ${br ? `<span class="mp-bridge-pill">已内置 ${esc(br.engine)} 积木</span>` : ""}
        </div>
        <div class="card-body">
          <div class="card-head">
            <div class="card-title">${esc(it.name_zh)}</div>
            <span class="card-code">${esc(it.name_en)}</span>
          </div>
          <div class="card-desc">${esc(it.meaning_zh)}</div>
          <div class="prompt-box">${esc(it.prompt_zh || it.prompt_en)}</div>
          ${br ? `<div class="card-desc" style="color:#7dd3fc;font-size:11.5px;">引擎直连：${esc(br.api)}</div>` : ""}
          <div class="card-actions">
            <button class="btn-sm accent" data-copy="${esc(fullCopy)}">一键复制给 AI</button>
            <button class="btn-sm" data-copy="${esc(it.prompt_en || it.name_en)}">复制英文词</button>
          </div>
        </div>
      </div>`;
  }).join("");
  grid.querySelectorAll("canvas[data-mpid]").forEach((cv) => mpObserver.observe(cv));
}
renderMotionPromptGrid();

// ---------------------------------------------------------------------------
// TAB 4: 200 Years Film History Styles & Creator Profiles
// ---------------------------------------------------------------------------
const profilesGrid = document.getElementById("profiles-grid");
if ((ATLAS.profiles || []).length) {
  profilesGrid.innerHTML = ATLAS.profiles.map((pf) => {
    const usePrompt = `本期视频请直接挂载我的个人指纹档案「${pf.name}」（profile=${pf.id}，品牌名：${pf.brand}，节奏：${pf.editing_style}，动效吸睛档位：${pf.motion_boost}）。`;
    return `
      <div class="card">
        <div class="card-body">
          <div class="card-head">
            <div class="card-title">${esc(pf.name)}</div>
            <span class="card-code">${esc(pf.id)}</span>
          </div>
          <div class="tags">
            <span class="tag bridge">品牌: ${esc(pf.brand)}</span>
            <span class="tag">底风: ${esc(pf.base_aesthetic)}</span>
            <span class="tag">节奏: ${esc(pf.editing_style)}</span>
            <span class="tag good">动效增强: ${esc(pf.motion_boost)}</span>
          </div>
          <div class="card-desc">${esc(pf.notes || pf.outro_cta || "")}</div>
          ${(pf.signature_moves || []).length ? `<div class="card-desc">招牌动作编号：${esc(pf.signature_moves.join(" "))}</div>` : ""}
          <div class="card-actions">
            <button class="btn-sm accent" data-copy="${esc(usePrompt)}">复制挂载指令给 AI</button>
          </div>
        </div>
      </div>`;
  }).join("");
} else {
  profilesGrid.innerHTML = `<div class="card-desc">暂无个人指纹档案，直接告诉 AI 你的专属色、频道名和节奏偏好即可一键新建。</div>`;
}

let fhEraFilter = "all";
const fhEras = (ATLAS.film_history && ATLAS.film_history.eras) || [];
const fhStyles = (ATLAS.film_history && ATLAS.film_history.styles) || [];
const fhEraBar = document.getElementById("fh-era-filters");
fhEraBar.innerHTML =
  `<button class="pill-btn active" data-era="all">全部年代 (${fhStyles.length})</button>` +
  fhEras.map((e) => `<button class="pill-btn" data-era="${esc(e.id)}">${esc(e.label)}</button>`).join("");
fhEraBar.querySelectorAll("[data-era]").forEach((btn) => {
  btn.addEventListener("click", () => {
    fhEraFilter = btn.dataset.era;
    fhEraBar.querySelectorAll("[data-era]").forEach((b) => b.classList.toggle("active", b === btn));
    renderFilmHistoryGrid();
  });
});
document.getElementById("search-fh").addEventListener("input", renderFilmHistoryGrid);

function renderFilmHistoryGrid() {
  const q = (document.getElementById("search-fh").value || "").trim().toLowerCase();
  const list = fhStyles.filter((s) => {
    if (fhEraFilter !== "all" && s.era !== fhEraFilter) return false;
    if (!q) return true;
    const hay = `${s.year} ${s.name_zh} ${s.name_en} ${s.desc_zh} ${s.prompt_zh} ${s.prompt_en} ${(s.tags || []).join(" ")}`.toLowerCase();
    return hay.includes(q);
  });
  document.getElementById("fh-grid").innerHTML = list.map((s) => {
    const pal = s.palette || ["#18171A", "#8554E8", "#F6F5FB"];
    return `
      <div class="card">
        <div class="fh-banner">
          ${pal.map((c) => `<div class="fh-stripe" style="background:${esc(c)}"></div>`).join("")}
          <span class="fh-year">${esc(s.year)} · 推荐主题 ${esc(s.recommended_theme || "saas_violet")}</span>
        </div>
        <div class="card-body">
          <div class="card-head">
            <div class="card-title">${esc(s.name_zh)}</div>
            <span class="card-code">${esc(s.name_en)}</span>
          </div>
          <div class="card-desc">${esc(s.desc_zh)}</div>
          <div class="tags">${(s.tags || []).map((t) => `<span class="tag">${esc(t)}</span>`).join("")}</div>
          <div class="prompt-box">${esc(s.prompt_zh)}</div>
          <div class="card-actions">
            <button class="btn-sm accent" data-copy="${esc(s.prompt_zh)}">复制中文提示词</button>
            <button class="btn-sm" data-copy="${esc(s.prompt_en)}">复制英文提示词</button>
          </div>
        </div>
      </div>`;
  }).join("");
}
renderFilmHistoryGrid();

// Unified click-to-copy delegation
document.addEventListener("click", (ev) => {
  const btn = ev.target.closest("[data-copy]");
  if (!btn) return;
  copyText(btn.getAttribute("data-copy"), "已复制，可直接粘贴给 AI 使用");
});
</script>
</body>
</html>
"""
