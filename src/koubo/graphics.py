"""使用 Playwright 调用本机 Chrome 逐帧渲染动态图形模板（支持多进程并行分片、精准静态帧缓存与按需透明背景叠层）。"""

from __future__ import annotations

import atexit
import base64
import concurrent.futures
import os
import queue
import sys
import threading
import time
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from playwright.sync_api import sync_playwright

from .config import DEFAULT_FPS, DEFAULT_HEIGHT, DEFAULT_WIDTH, ROOT_DIR, STAGE_HTML_PATH, TOP_BAR_HEIGHT, resolve_canvas_size
from .framecache import collect_stage_video_refs, extract_video_frames, frame_uri_pattern
from . import media as _media_mod

_TRANSPARENT_CSS = """
html.koubo-bg-transparent,
html.koubo-bg-transparent body,
html.koubo-bg-transparent #stage {
  background: transparent !important;
  background-image: none !important;
}
html.koubo-bg-transparent #bg-light,
html.koubo-bg-transparent #bg-dark,
html.koubo-bg-transparent #bg-dark-wall,
html.koubo-bg-transparent .bg-photo {
  opacity: 0 !important;
  visibility: hidden !important;
}
"""

# 进程级常驻 Playwright 句柄（仅多进程 worker 内复用，避免反复启停 Chrome）
_WORKER_STATE: dict[str, Any] = {}


_CHROME_ARGS = [
    "--disable-gpu-sandbox",
    "--allow-file-access-from-files",
    "--enable-webgl",
    "--ignore-gpu-blocklist",
    "--enable-gpu-rasterization",
    "--force_high_performance_gpu",
    *(["--use-gl=angle", "--use-angle=d3d11"] if sys.platform == "win32" else []),
]


def _cleanup_worker_browser() -> None:
    browser = _WORKER_STATE.pop("browser", None)
    pw = _WORKER_STATE.pop("pw", None)
    _WORKER_STATE.clear()
    try:
        if browser is not None:
            browser.close()
    except Exception:
        pass
    try:
        if pw is not None:
            pw.stop()
    except Exception:
        pass


def resolve_stage_plugins(
    base_dir: Path | None,
    storyboard: dict[str, Any],
) -> tuple[list[Path], list[Path]]:
    """解析项目级轻量舞台扩展插件（custom_stage.css / custom_stage.js 或 meta.custom_css / meta.custom_js）。"""
    if base_dir is None:
        return [], []
    proj = Path(base_dir).resolve()
    meta = storyboard.get("meta") or {}

    def _collect(default_name: str, meta_key: str) -> list[Path]:
        raw = meta.get(meta_key)
        candidates: list[Path] = []
        if isinstance(raw, str) and raw.strip():
            candidates.append((proj / raw.strip()).resolve())
        elif isinstance(raw, list):
            for item in raw:
                if isinstance(item, str) and item.strip():
                    candidates.append((proj / item.strip()).resolve())
        default_path = (proj / default_name).resolve()
        if default_path.is_file() and default_path not in candidates:
            candidates.append(default_path)
        out: list[Path] = []
        seen: set[Path] = set()
        for c in candidates:
            if c.is_file() and c not in seen:
                seen.add(c)
                out.append(c)
        return out

    return _collect("custom_stage.css", "custom_css"), _collect("custom_stage.js", "custom_js")


def _inject_stage_plugins(page: Any, css_texts: Sequence[str], js_texts: Sequence[str]) -> None:
    """将项目轻量 CSS/JS 插件注入到共享舞台页面（无需整份拷贝 templates/stage.html）。"""
    for css in css_texts:
        if css.strip():
            page.add_style_tag(content=css)
    for js in js_texts:
        if js.strip():
            page.add_script_tag(content=js)


_WAIT_IMAGES_JS = """() => Promise.all(Array.from(document.images).map(img =>
    img.complete
        ? (img.decode ? img.decode().catch(() => {}) : Promise.resolve())
        : new Promise(r => { img.onload = img.onerror = r; })
))"""

_STEP_AND_CHECK_INIT_JS = r"""
(() => {
  if (window.__kouboStepAndCheck) return;
  window.__kouboLastDomSig = null;
  window.__kouboDecodedSrcs = new Set();
  window.__kouboStepAndCheck = async function (t, wantAlpha, wantDepth, allowDomCache) {
    const docEl = document.documentElement;
    if (docEl.classList.contains("koubo-bg-transparent") !== Boolean(wantAlpha)) {
      docEl.classList.toggle("koubo-bg-transparent", Boolean(wantAlpha));
    }
    const curDepth = docEl.dataset.kouboDepthPass || "all";
    if (curDepth !== wantDepth && window.KouboStage && typeof window.KouboStage.setDepthPass === "function") {
      window.KouboStage.setDepthPass(wantDepth);
    }
    window.renderAt(t);

    const imgs = document.images;
    if (imgs && imgs.length) {
      const pending = [];
      for (let i = 0; i < imgs.length; i++) {
        const im = imgs[i];
        const src = im.currentSrc || im.src || "";
        if (!im.complete) {
          pending.push(new Promise((r) => { im.onload = im.onerror = r; }));
        } else if (src && !window.__kouboDecodedSrcs.has(src)) {
          window.__kouboDecodedSrcs.add(src);
          if (im.decode) pending.push(im.decode().catch(() => {}));
        }
      }
      if (pending.length) {
        await Promise.all(pending);
      }
    }

    if (!allowDomCache) {
      window.__kouboLastDomSig = null;
      return false;
    }

    const layer = document.getElementById("scenes-layer");
    if (!layer) {
      window.__kouboLastDomSig = null;
      return false;
    }
    if (layer.querySelector("canvas, video") !== null) {
      window.__kouboLastDomSig = null;
      return false;
    }
    if (typeof layer.getAnimations === "function") {
      const anims = layer.getAnimations({ subtree: true });
      for (let i = 0; i < anims.length; i++) {
        if (anims[i].playState === "running") {
          window.__kouboLastDomSig = null;
          return false;
        }
      }
    }

    const stage = document.getElementById("stage");
    const bgDark = document.getElementById("bg-dark");
    const wall = document.getElementById("bg-dark-wall");
    const topbar = document.getElementById("topbar");
    const tbHidden = topbar ? topbar.classList.contains("is-hidden") : true;
    const tbSig = tbHidden ? "H" : (
      topbar.className + "|" +
      (document.getElementById("rec-text")?.textContent || "") + "|" +
      (document.getElementById("rec-dot")?.style.opacity || "") + "|" +
      (document.getElementById("chapter-pill")?.style.left || "") + "|" +
      (document.getElementById("chapter-pill")?.style.width || "") + "|" +
      (document.getElementById("flip-d1")?.textContent || "") +
      (document.getElementById("flip-d2")?.textContent || "") + "|" +
      (document.getElementById("flip-chap-title")?.textContent || "")
    );
    const sig =
      (wantAlpha ? "1" : "0") + "|" + wantDepth + "|" +
      (docEl.getAttribute("data-aesthetic") || "") + "|" +
      (stage ? stage.className : "") + "|" +
      (bgDark ? (bgDark.className + ":" + bgDark.style.opacity) : "") + "|" +
      (wall ? wall.style.transform : "") + "|" +
      tbSig + "||" + layer.innerHTML;

    if (sig === window.__kouboLastDomSig) {
      return true;
    }
    window.__kouboLastDomSig = sig;
    return false;
  };
})();
"""


def _capture_cdp_frame(cdp: Any, want_alpha: bool) -> bytes:
    if want_alpha:
        res = cdp.send("Page.captureScreenshot", {"format": "png", "optimizeForSpeed": True})
    else:
        res = cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 91, "optimizeForSpeed": True})
    return base64.b64decode(res["data"])


def _estimate_storyboard_duration(storyboard: dict[str, Any]) -> float:
    meta = storyboard.get("meta") or {}
    dur = float(meta.get("duration", 0.0) or 0.0)
    for sc in storyboard.get("scenes") or []:
        dur = max(dur, float(sc.get("end", 0.0) or 0.0))
    for mc in storyboard.get("media_clips") or []:
        dur = max(dur, float(mc.get("end", 0.0) or 0.0))
    return max(dur, 1.0)


def _fallback_media_layout_payload(
    storyboard: dict[str, Any],
    base_dir: Path | None,
    width: int,
    height: int,
    topbar_h: int,
) -> dict[str, Any]:
    """当 media.build_media_layout_payload 尚未就绪时按契约 X3 构造 _media_layout 兜底。"""
    proj = Path(base_dir).resolve() if base_dir is not None else ROOT_DIR
    dur = _estimate_storyboard_duration(storyboard)
    clips = _media_mod.normalize_media_clips(
        proj,
        storyboard,
        duration=dur,
        canvas_w=width,
        canvas_h=height,
        topbar_h=topbar_h,
    )
    layout_map: dict[str, Any] = {}
    for c in clips:
        if c.get("keys"):
            keys = c["keys"]
        else:
            bx, by, bw, bh = c["box"]
            box_xyxy = [int(bx), int(by), int(bx + bw), int(by + bh)]
            keys = [{"t": round(float(c["start"]), 4), "box": box_xyxy, "inner": list(box_xyxy)}]
        layout_map[c["id"]] = {
            "start": round(float(c["start"]), 4),
            "end": round(float(c["end"]), 4),
            "layout": c["layout"],
            "frame": c.get("frame", "none"),
            "radius": int(c.get("radius", 0)),
            "keys": keys,
            "src_w": int(c.get("src_width", 0)),
            "src_h": int(c.get("src_height", 0)),
            "upscale": round(float(c.get("upscale", 1.0)), 4),
        }
    return layout_map


def prepare_storyboard_payload(
    storyboard: dict[str, Any],
    base_dir: Path | None = None,
    canvas_w: int | None = None,
    canvas_h: int | None = None,
    extract_stage_videos: bool = True,
) -> tuple[dict[str, Any], list[tuple[float, float]]]:
    """构建传给 window.loadStoryboard 的增强载荷（注入契约 X3 _media_layout 与契约 X4 _stage_video）。"""
    meta = dict(storyboard.get("meta") or {})
    if base_dir is not None and not meta.get("base_uri"):
        meta["base_uri"] = Path(base_dir).resolve().as_uri()
    width, height, _ = resolve_canvas_size(meta)
    if canvas_w is not None:
        width = int(canvas_w)
    if canvas_h is not None:
        height = int(canvas_h)
    meta["width"] = width
    meta["height"] = height
    fps = int(meta.get("fps", DEFAULT_FPS) or DEFAULT_FPS)

    sb_payload = dict(storyboard)
    sb_payload["meta"] = meta

    # 契约 X3：注入 _media_layout（Python 为权威布局求解器，JS 仅镜像读取）
    if "_media_layout" not in sb_payload or not isinstance(sb_payload.get("_media_layout"), dict):
        aesthetic = str(meta.get("aesthetic", "saas_violet")).strip().lower()
        default_tb = 0 if (aesthetic == "cinema_atelier" or meta.get("chrome") == "none") else TOP_BAR_HEIGHT
        topbar_h = int(meta.get("topbar_height", default_tb))
        if hasattr(_media_mod, "build_media_layout_payload"):
            sb_payload["_media_layout"] = _media_mod.build_media_layout_payload(
                Path(base_dir).resolve() if base_dir is not None else ROOT_DIR,
                storyboard,
                duration=_estimate_storyboard_duration(storyboard),
                canvas_w=width,
                canvas_h=height,
                topbar_h=topbar_h,
            )
        else:
            sb_payload["_media_layout"] = _fallback_media_layout_payload(
                storyboard, base_dir, width, height, topbar_h
            )

    # 契约 X4：扫描舞台内嵌视频并预抽帧，注入 _stage_video
    refs, stage_video_iv = collect_stage_video_refs(storyboard)
    existing_sv = sb_payload.get("_stage_video")
    stage_video_map: dict[str, Any] = dict(existing_sv) if isinstance(existing_sv, dict) else {}
    if extract_stage_videos and refs:
        proj = Path(base_dir).resolve() if base_dir is not None else ROOT_DIR
        for ref in refs:
            if ref in stage_video_map:
                continue
            resolved = _media_mod.resolve_media_path(proj, ref)
            if not resolved.is_file():
                continue
            info = extract_video_frames(resolved, fps=fps, max_w=960)
            stage_video_map[ref] = {
                "uri_pattern": frame_uri_pattern(info),
                "fps": int(info["fps"]),
                "count": int(info["count"]),
                "w": int(info["w"]),
                "h": int(info["h"]),
            }
    if stage_video_map or "_stage_video" not in sb_payload:
        sb_payload["_stage_video"] = stage_video_map

    return sb_payload, stage_video_iv


def _init_worker_browser(
    html_uri: str,
    sb_payload: dict[str, Any],
    width: int,
    height: int,
    has_transparent: bool,
    plugin_css: list[str] | None = None,
    plugin_js: list[str] | None = None,
) -> None:
    atexit.register(_cleanup_worker_browser)
    pw = sync_playwright().start()
    browser = pw.chromium.launch(
        channel="chrome",
        headless=True,
        args=_CHROME_ARGS,
    )
    page = browser.new_page(
        viewport={"width": width, "height": height},
        device_scale_factor=1,
    )
    cdp = page.context.new_cdp_session(page)
    page.goto(html_uri, wait_until="load")
    page.evaluate("() => document.fonts.ready")
    if has_transparent:
        page.add_style_tag(content=_TRANSPARENT_CSS)
    _inject_stage_plugins(page, plugin_css or [], plugin_js or [])
    page.evaluate("sb => window.loadStoryboard(sb)", sb_payload)
    page.evaluate(_WAIT_IMAGES_JS)
    page.add_script_tag(content=_STEP_AND_CHECK_INIT_JS)
    _WORKER_STATE["pw"] = pw
    _WORKER_STATE["browser"] = browser
    _WORKER_STATE["page"] = page
    _WORKER_STATE["cdp"] = cdp
    _WORKER_STATE["alpha_mode"] = False
    _WORKER_STATE["cdp_alpha"] = None
    _WORKER_STATE["depth_pass"] = "all"


def _collect_animated_intervals(
    storyboard: dict[str, Any],
    transparent_intervals: Sequence[tuple[float, float]] | None = None,
) -> list[tuple[float, float]]:
    """收集存在连续帧间动画变化的时间区间，用于精准静态帧缓存判断。"""
    intervals: list[tuple[float, float]] = []
    aes = str((storyboard.get("meta") or {}).get("aesthetic", "saas_violet")).strip().lower()
    is_legacy = aes == "legacy"

    for ch in storyboard.get("chapters", []):
        st = float(ch.get("start", 0.0))
        intervals.append((st - 0.08, st + 0.36))

    for kf in storyboard.get("person", []):
        t = float(kf.get("t", 0.0))
        dur = float(kf.get("dur", 0.55))
        intervals.append((t - 0.08, t + dur + 0.16))

    for sw in storyboard.get("theme_switches", []):
        t = float(sw.get("t", 0.0))
        dur = float(sw.get("dur", 0.6))
        intervals.append((t - 0.08, t + dur + 0.16))

    for a, b in transparent_intervals or []:
        intervals.append((a - 0.10, a + 0.22))
        intervals.append((b - 0.22, b + 0.10))

    # 真正存在连续逐帧位移/粒子/波形/旋转的组件才标记全段逐帧渲染
    continuous_anim_tpls = {
        "pipeline",
        "chapter_bumper",
        "browser_agent",
        "speed_race",
        "counter_equation",
        "radar_to_sheet",
        "orbit_3d_ring",
        "scroll_converge",
        "stage_wall_3d",
        "particle_converge",
        "deck_shuffle_3d",
        "beam_hub_matrix",
        "kinetic_typo_stomp",
        "paper_balance_scale",
        "sticker_relay_handoff",
        "masonry_media_collage",
        "spotlight_x_ray",
        "console_hud_telemetry",
        "terminal_code_matrix",
        "highlighter_doc_extract",
        "phone_mockup_reels",
        "danmaku_barrage_storm",
        "before_after_wipe",
        "glitch_cyber_alert",
        "stamp_verdict_seal",
        "funnel_conversion",
        "radar_pentagon_chart",
        "bar_race_leaderboard",
        "timeline_evolution",
        "mindmap_burst",
        "magazine_editorial_split",
        "atelier_title_plate",
        "ar_spatial_orbit_3d",
        "vision_curved_terminal_3d",
        "shader_tyndall_reveal",
        "bento_glass_stack_3d",
        "prism_metric_monolith_3d",
        "spatial_carousel_deck_3d",
        # 新增 7 个可组合语法原语（Track C motion_grammar.js）
        "kinetic_stamp_pop",
        "card_stack_3d",
        "card_flip_reveal",
        "framed_media_callout",
        "parallax_wall_hero",
        "timeline_graph_flow",
        "asymmetric_focus_morph",
    }

    # SaaS 高定/研报卡片类：精确标注入场、内部元素生长与离场窗，中间稳定展示期直接命中 0ms 静态缓存
    saas_settled_tpls = {
        "saas_hero_metric": 1.05,
        "saas_compare_flow": 1.15,
        "saas_receipt_verdict": 1.45,
        "saas_sidebar_showcase": 0.95,
        "saas_curve_flow": 1.60,
        "saas_window_stage": 1.35,
        "editorial_stat_sheet": 1.45,
        "cinema_stage_chart": 1.95,
        "floating_wing_badges": 1.35,
    }

    # 内置常规可静默缓存模板集合（非此集合的插件自定义模板默认视为逐帧动画，避免缓存误冻结）
    known_settled_tpls = set(saas_settled_tpls.keys()) | {
        "person_callout",
        "kinetic_hero",
        "myth_buster",
        "social_feed_sim",
        "split_showcase",
        "title_card",
        "bullets",
        "quote",
        "compare",
        "metrics",
    }

    for sc in storyboard.get("scenes", []):
        st = float(sc.get("start", 0.0))
        ed = float(sc.get("end", 0.0))
        tpl = str(sc.get("template", ""))
        data = sc.get("data") or {}

        is_custom_unknown = (tpl not in continuous_anim_tpls) and (tpl not in known_settled_tpls)
        if (
            tpl in continuous_anim_tpls
            or sc.get("animated") is True
            or (is_custom_unknown and sc.get("animated") is not False)
            or (is_legacy and sc.get("theme") == "dark")
        ):
            intervals.append((st, ed))
            continue

        enter_span = saas_settled_tpls.get(tpl, 0.72)
        intervals.append((st - 0.06, min(ed, st + enter_span)))
        intervals.append((max(st, ed - 0.30), ed + 0.06))

        # 若 saas_sidebar_showcase 自动均分切换 tab，为每次切换点预留重绘窗
        if tpl == "saas_sidebar_showcase" and not data.get("active_at"):
            tabs = data.get("tabs") or []
            if len(tabs) > 1 and ed > st:
                seg = (ed - st) / len(tabs)
                for k in range(1, len(tabs)):
                    sw_t = st + k * seg
                    intervals.append((sw_t - 0.05, sw_t + 0.12))

        for key in ("reveal_at", "active_at", "anim_at", "beats", "setup_at", "strike_at", "rows_at", "clicks"):
            val = data.get(key)
            if isinstance(val, list):
                for rt in val:
                    r = float(rt)
                    intervals.append((r - 0.08, r + 0.56))
        if data.get("punch_at") is not None:
            p = float(data["punch_at"])
            intervals.append((p - 0.08, p + 0.56))

        et = sc.get("enter_transition")
        if isinstance(et, dict) and et.get("kind"):
            et_dur = max(0.2, float(et.get("dur_ms", 400)) / 1000.0)
            intervals.append((st - 0.08, min(ed + 0.08, st + et_dur + 0.16)))

    return intervals


def collect_media_sandwich_intervals(
    storyboard: dict[str, Any],
) -> list[tuple[float, float]]:
    """收集需要 stage_bg -> framed media -> stage_fg 三层夹心合成的镜头区间（契约 X2）。"""
    intervals: list[tuple[float, float]] = []
    for sc in storyboard.get("scenes", []):
        st = float(sc.get("start", 0.0))
        ed = float(sc.get("end", 0.0))
        if ed <= st:
            continue
        layer = str(sc.get("layer", "")).strip().lower()
        tpl = str(sc.get("template", "")).strip()
        if layer == "media_sandwich" or (
            tpl == "framed_media_callout" and layer not in ("stage", "over_person", "ar_sandwich")
        ):
            intervals.append((st, ed))
    return intervals


def collect_overlay_scene_intervals(
    storyboard: dict[str, Any],
    include_media_sandwich: bool = False,
) -> tuple[list[tuple[float, float]], ...]:
    """收集 over_person、ar_sandwich（以及可选 media_sandwich）场景区间。"""
    meta = storyboard.get("meta") or {}
    no_presenter = bool(meta.get("no_presenter"))
    person_kfs = sorted(storyboard.get("person") or [{"t": 0.0, "mode": "full"}], key=lambda x: float(x.get("t", 0.0)))

    def _person_visible_at(t_mid: float) -> bool:
        if no_presenter:
            return False
        cur = person_kfs[0]
        for kf in person_kfs:
            if t_mid >= float(kf.get("t", 0.0)) - 0.05:
                cur = kf
            else:
                break
        return str(cur.get("mode", "full")).strip().lower() != "hidden"

    over_person: list[tuple[float, float]] = []
    ar_sandwich: list[tuple[float, float]] = []
    media_sandwich: list[tuple[float, float]] = []
    for sc in storyboard.get("scenes", []):
        st = float(sc.get("start", 0.0))
        ed = float(sc.get("end", 0.0))
        if ed <= st:
            continue
        layer = str(sc.get("layer", "")).strip().lower()
        tpl = str(sc.get("template", "")).strip()
        if layer == "over_person":
            over_person.append((st, ed))
        elif layer == "ar_sandwich" or (tpl == "ar_spatial_orbit_3d" and layer != "stage"):
            if _person_visible_at((st + ed) * 0.5):
                ar_sandwich.append((st, ed))
            else:
                over_person.append((st, ed))
        elif layer == "media_sandwich" or (
            tpl == "framed_media_callout" and layer not in ("stage", "over_person", "ar_sandwich")
        ):
            media_sandwich.append((st, ed))
    if include_media_sandwich:
        return over_person, ar_sandwich, media_sandwich
    return over_person, ar_sandwich


def _in_intervals(t: float, intervals: Sequence[tuple[float, float]]) -> bool:
    for a, b in intervals:
        if a <= t <= b:
            return True
    return False


def _state_signature(storyboard: dict[str, Any], t: float) -> tuple[Any, ...]:
    """生成当前时间点激活场景与章节的结构签名，确保静态帧绝不跨场景误复用。"""
    active_scenes = tuple(
        (idx, sc.get("template", ""))
        for idx, sc in enumerate(storyboard.get("scenes", []))
        if float(sc.get("start", 0.0)) <= t <= float(sc.get("end", 0.0))
    )
    ch_idx = 0
    for idx, ch in enumerate(storyboard.get("chapters", [])):
        if t >= float(ch.get("start", 0.0)):
            ch_idx = idx
    return (ch_idx, active_scenes)


def _resolve_depth_and_alpha(
    t: float,
    force_depth: str | None,
    ar_front_iv: Sequence[tuple[float, float]],
    stage_bg_iv: Sequence[tuple[float, float]],
    trans_iv: Sequence[tuple[float, float]],
) -> tuple[str, bool]:
    if force_depth:
        want_depth = force_depth
    elif ar_front_iv and _in_intervals(t, ar_front_iv):
        want_depth = "front"
    elif stage_bg_iv and _in_intervals(t, stage_bg_iv):
        want_depth = "stage_bg"
    else:
        want_depth = "all"
    # 契约 X2：stage_bg 保持不透明（除非自身落在透明底纹区间）；front/back/stage_fg 为透明 BGRA
    want_alpha = (want_depth in ("front", "back", "stage_fg")) or (
        bool(trans_iv) and _in_intervals(t, trans_iv)
    )
    return want_depth, want_alpha


def _render_chunk_worker(
    payload: tuple[
        list[float],
        list[tuple[float, float]],
        list[tuple[float, float]],
        dict[str, Any],
        bool,
        bool,
        list[tuple[float, float]],
        str | None,
        list[tuple[float, float]],
        list[tuple[float, float]],
    ],
) -> tuple[list[tuple[bool, bytes | None]], int, int, int]:
    """多进程 worker 内执行连续分片截帧，返回紧凑压缩字节流列表及统计信息。"""
    (
        chunk_times,
        anim_intervals,
        trans_iv,
        storyboard,
        use_cache,
        is_legacy,
        ar_front_iv,
        force_depth,
        stage_bg_iv,
        stage_video_iv,
    ) = payload
    page = _WORKER_STATE["page"]
    cdp = _WORKER_STATE["cdp"]
    cur_cdp_alpha = _WORKER_STATE.get("cdp_alpha")

    results: list[tuple[bool, bytes | None]] = []
    cached_sig: tuple[Any, ...] | None = None
    cached_sec = -1
    cached_was_static = False
    cached_alpha = False
    cached_depth = "all"
    has_prev = False

    render_count = 0
    cache_hits = 0
    alpha_renders = 0

    for t in chunk_times:
        sec = int(t)
        want_depth, want_alpha = _resolve_depth_and_alpha(t, force_depth, ar_front_iv, stage_bg_iv, trans_iv)
        has_sv = bool(stage_video_iv) and _in_intervals(t, stage_video_iv)
        is_static = (
            use_cache
            and (want_depth in ("all", "stage_bg"))
            and (not has_sv)
            and (not _in_intervals(t, anim_intervals))
        )
        sig = _state_signature(storyboard, t) if is_static else None

        if (
            is_static
            and has_prev
            and cached_was_static
            and want_alpha == cached_alpha
            and want_depth == cached_depth
            and sig == cached_sig
            and ((not is_legacy) or sec == cached_sec)
        ):
            cache_hits += 1
            results.append((want_alpha, None))
            continue

        # 浏览器端精确 DOM 状态等价检查：即使落在连续动画模板的停顿/落定段，只要 DOM 与样式完全相同且无 canvas/video/CSS 动画，即 0ms 复用上帧
        allow_dom_cache = bool(use_cache and has_prev and (not has_sv))
        dom_same = bool(
            page.evaluate(
                "args => window.__kouboStepAndCheck(args[0], args[1], args[2], args[3])",
                [float(t), want_alpha, want_depth, allow_dom_cache],
            )
        )
        if dom_same and want_alpha == cached_alpha and want_depth == cached_depth:
            cache_hits += 1
            cached_sig = sig
            cached_sec = sec
            cached_was_static = is_static
            results.append((want_alpha, None))
            continue

        if want_alpha != cur_cdp_alpha:
            if want_alpha:
                cdp.send("Emulation.setDefaultBackgroundColorOverride", {"color": {"r": 0, "g": 0, "b": 0, "a": 0}})
            else:
                cdp.send("Emulation.setDefaultBackgroundColorOverride", {})
            cur_cdp_alpha = want_alpha

        raw_bytes = _capture_cdp_frame(cdp, want_alpha)
        if want_alpha:
            alpha_renders += 1

        render_count += 1
        has_prev = True
        cached_sig = sig
        cached_sec = sec
        cached_was_static = is_static
        cached_alpha = want_alpha
        cached_depth = want_depth
        results.append((want_alpha, raw_bytes))

    _WORKER_STATE["alpha_mode"] = want_alpha if chunk_times else bool(_WORKER_STATE.get("alpha_mode", False))
    _WORKER_STATE["cdp_alpha"] = cur_cdp_alpha
    _WORKER_STATE["depth_pass"] = want_depth if chunk_times else str(_WORKER_STATE.get("depth_pass", "all"))
    return results, render_count, cache_hits, alpha_renders


def _decode_encoded_frame(raw_bytes: bytes, want_alpha: bool, t_hint: float) -> np.ndarray:
    arr = np.frombuffer(raw_bytes, dtype=np.uint8)
    if want_alpha:
        frame = cv2.imdecode(arr, cv2.IMREAD_UNCHANGED)
        if frame is None:
            raise RuntimeError(f"Chrome 透明 PNG 截图解码失败 (t={t_hint:.3f})")
        if frame.ndim == 3 and frame.shape[2] == 3:
            alpha_ch = np.full((frame.shape[0], frame.shape[1], 1), 255, dtype=np.uint8)
            frame = np.concatenate([frame, alpha_ch], axis=2)
        return frame
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame is None:
        raise RuntimeError(f"Chrome 截图解码失败 (t={t_hint:.3f})")
    return frame


def _resolve_worker_count(total_frames: int, workers: int | None) -> int:
    if total_frames < 90:
        return 1
    if workers is not None:
        return max(1, min(8, int(workers)))
    env_val = os.environ.get("KOUBO_RENDER_WORKERS", "").strip()
    if env_val.isdigit():
        return max(1, min(8, int(env_val)))
    cpu = os.cpu_count() or 2
    if total_frames >= 360:
        return max(1, min(6, cpu // 2))
    return max(1, min(4, cpu // 3))


def _decode_chunk_frames(
    ch_times: list[float],
    encoded_list: list[tuple[bool, bytes | None]],
) -> list[np.ndarray]:
    decoded: list[np.ndarray] = []
    last_decoded: np.ndarray | None = None
    for t_val, (want_alpha, raw_bytes) in zip(ch_times, encoded_list):
        if raw_bytes is None and last_decoded is not None:
            decoded.append(last_decoded)
        else:
            assert raw_bytes is not None
            frame = _decode_encoded_frame(raw_bytes, want_alpha, t_val)
            last_decoded = frame
            decoded.append(frame)
    return decoded


def render_graphics_frames(
    storyboard: dict[str, Any],
    times: Sequence[float],
    use_cache: bool = True,
    stage_html_path: Path | None = None,
    transparent_intervals: Sequence[tuple[float, float]] | None = None,
    base_dir: Path | None = None,
    workers: int | None = None,
    ar_front_intervals: Sequence[tuple[float, float]] | None = None,
    force_depth_pass: str | None = None,
    stage_bg_intervals: Sequence[tuple[float, float]] | None = None,
) -> Iterator[np.ndarray]:
    """按时间点列表依次生成图形帧（常规段/stage_bg 为 BGR，透明叠层段/stage_fg/ar 为 BGRA）。"""
    html_path = (
        stage_html_path
        if (stage_html_path is not None and stage_html_path.is_file())
        else STAGE_HTML_PATH
    )
    if not html_path.is_file():
        raise FileNotFoundError(f"找不到模板文件: {html_path}")

    sb_payload, stage_video_iv = prepare_storyboard_payload(
        storyboard, base_dir=base_dir, extract_stage_videos=True
    )
    meta = sb_payload["meta"]
    width = int(meta["width"])
    height = int(meta["height"])
    aes = str(meta.get("aesthetic", "saas_violet")).strip().lower()
    is_legacy = aes == "legacy"

    plugin_css_paths, plugin_js_paths = resolve_stage_plugins(base_dir, storyboard)
    plugin_css_texts = [p.read_text(encoding="utf-8") for p in plugin_css_paths]
    plugin_js_texts = [p.read_text(encoding="utf-8") for p in plugin_js_paths]

    trans_iv = list(transparent_intervals or [])
    ar_front_iv = list(ar_front_intervals or [])
    stage_bg_iv = list(stage_bg_intervals or [])
    combined_trans_iv = trans_iv + ar_front_iv
    need_transparent_css = bool(combined_trans_iv) or (force_depth_pass in ("front", "back", "stage_fg"))
    anim_intervals = (
        _collect_animated_intervals(storyboard, combined_trans_iv) + list(stage_video_iv)
        if use_cache
        else []
    )
    times_list = [float(x) for x in times]
    total_req = len(times_list)
    n_workers = _resolve_worker_count(total_req, workers)

    render_count = 0
    cache_hits = 0
    alpha_renders = 0
    t_start = time.perf_counter()

    if n_workers > 1:
        # 细粒度连续分片（24-45 帧），均衡动静块负载并结合后台解码预取
        chunk_size = max(24, min(45, (total_req + n_workers * 4 - 1) // (n_workers * 4)))
        chunks = [times_list[i : i + chunk_size] for i in range(0, total_req, chunk_size)]
        html_uri = html_path.as_uri()
        with concurrent.futures.ProcessPoolExecutor(
            max_workers=n_workers,
            initializer=_init_worker_browser,
            initargs=(html_uri, sb_payload, width, height, need_transparent_css, plugin_css_texts, plugin_js_texts),
        ) as pool:
            futs = [
                pool.submit(
                    _render_chunk_worker,
                    (
                        ch,
                        anim_intervals,
                        combined_trans_iv,
                        storyboard,
                        use_cache,
                        is_legacy,
                        ar_front_iv,
                        force_depth_pass,
                        stage_bg_iv,
                        stage_video_iv,
                    ),
                )
                for ch in chunks
            ]
            decoded_q: queue.Queue[tuple[str, Any]] = queue.Queue(maxsize=3)
            stop_ev = threading.Event()

            def _prefetch_decoder() -> None:
                try:
                    nonlocal render_count, cache_hits, alpha_renders
                    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as dec_pool:
                        pending_dec: list[concurrent.futures.Future[list[np.ndarray]]] = []
                        for ch_times, fut in zip(chunks, futs):
                            if stop_ev.is_set():
                                break
                            encoded_list, rc, chits, arend = fut.result()
                            render_count += rc
                            cache_hits += chits
                            alpha_renders += arend
                            pending_dec.append(dec_pool.submit(_decode_chunk_frames, ch_times, encoded_list))
                            if len(pending_dec) >= 2:
                                frames_blk = pending_dec.pop(0).result()
                                while not stop_ev.is_set():
                                    try:
                                        decoded_q.put(("ok", frames_blk), timeout=0.25)
                                        break
                                    except queue.Full:
                                        continue
                        for d_fut in pending_dec:
                            if stop_ev.is_set():
                                break
                            frames_blk = d_fut.result()
                            while not stop_ev.is_set():
                                try:
                                    decoded_q.put(("ok", frames_blk), timeout=0.25)
                                    break
                                except queue.Full:
                                    continue
                    if not stop_ev.is_set():
                        decoded_q.put(("done", None))
                except BaseException as exc:
                    if not stop_ev.is_set():
                        decoded_q.put(("err", exc))

            pref_thread = threading.Thread(target=_prefetch_decoder, daemon=True)
            pref_thread.start()
            try:
                while True:
                    kind, payload_blk = decoded_q.get()
                    if kind == "done":
                        break
                    if kind == "err":
                        raise payload_blk
                    for frame in payload_blk:
                        yield frame
            finally:
                stop_ev.set()
                while True:
                    try:
                        decoded_q.get_nowait()
                    except queue.Empty:
                        break
                pref_thread.join(timeout=5.0)
    else:
        cached_frame: np.ndarray | None = None
        cached_sig: tuple[Any, ...] | None = None
        cached_sec: int = -1
        cached_was_static = False
        cached_alpha = False
        cached_depth = "all"
        cur_cdp_alpha: bool | None = None

        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                channel="chrome",
                headless=True,
                args=_CHROME_ARGS,
            )
            try:
                page = browser.new_page(
                    viewport={"width": width, "height": height},
                    device_scale_factor=1,
                )
                cdp = page.context.new_cdp_session(page)
                page.goto(html_path.as_uri(), wait_until="load")
                page.evaluate("() => document.fonts.ready")
                if need_transparent_css:
                    page.add_style_tag(content=_TRANSPARENT_CSS)
                _inject_stage_plugins(page, plugin_css_texts, plugin_js_texts)
                page.evaluate("sb => window.loadStoryboard(sb)", sb_payload)
                page.evaluate(_WAIT_IMAGES_JS)
                page.add_script_tag(content=_STEP_AND_CHECK_INIT_JS)

                for t in times_list:
                    sec = int(t)
                    want_depth, want_alpha = _resolve_depth_and_alpha(
                        t, force_depth_pass, ar_front_iv, stage_bg_iv, combined_trans_iv
                    )
                    has_sv = bool(stage_video_iv) and _in_intervals(t, stage_video_iv)
                    is_static = (
                        use_cache
                        and (want_depth in ("all", "stage_bg"))
                        and (not has_sv)
                        and (not _in_intervals(t, anim_intervals))
                    )
                    sig = _state_signature(storyboard, t) if is_static else None

                    if (
                        is_static
                        and cached_frame is not None
                        and cached_was_static
                        and want_alpha == cached_alpha
                        and want_depth == cached_depth
                        and sig == cached_sig
                        and ((not is_legacy) or sec == cached_sec)
                    ):
                        cache_hits += 1
                        yield cached_frame
                        continue

                    allow_dom_cache = bool(use_cache and cached_frame is not None and (not has_sv))
                    dom_same = bool(
                        page.evaluate(
                            "args => window.__kouboStepAndCheck(args[0], args[1], args[2], args[3])",
                            [float(t), want_alpha, want_depth, allow_dom_cache],
                        )
                    )
                    if dom_same and cached_frame is not None and want_alpha == cached_alpha and want_depth == cached_depth:
                        cache_hits += 1
                        cached_sig = sig
                        cached_sec = sec
                        cached_was_static = is_static
                        yield cached_frame
                        continue

                    if want_alpha != cur_cdp_alpha:
                        if want_alpha:
                            cdp.send("Emulation.setDefaultBackgroundColorOverride", {"color": {"r": 0, "g": 0, "b": 0, "a": 0}})
                        else:
                            cdp.send("Emulation.setDefaultBackgroundColorOverride", {})
                        cur_cdp_alpha = want_alpha

                    raw_bytes = _capture_cdp_frame(cdp, want_alpha)
                    if want_alpha:
                        alpha_renders += 1
                    frame = _decode_encoded_frame(raw_bytes, want_alpha, t)

                    render_count += 1
                    cached_frame = frame
                    cached_sig = sig
                    cached_sec = sec
                    cached_was_static = is_static
                    cached_alpha = want_alpha
                    cached_depth = want_depth
                    yield frame
            finally:
                browser.close()

    elapsed = time.perf_counter() - t_start
    total = render_count + cache_hits
    if total > 0:
        eff_fps = total / max(elapsed, 1e-6)
        extra = f"，透明叠层 {alpha_renders} 帧" if alpha_renders else ""
        print(
            f"[graphics] 总请求 {total} 帧（{n_workers} 路并行，实际截图 {render_count} 帧，缓存命中 {cache_hits} 帧{extra}），"
            f"耗时 {elapsed:.2f}s，等效 {eff_fps:.1f} fps"
        )


def render_ar_depth_pass_frames(
    storyboard: dict[str, Any],
    times: Sequence[float],
    ar_intervals: Sequence[tuple[float, float]],
    depth_pass: str = "back",
    stage_html_path: Path | None = None,
    base_dir: Path | None = None,
    workers: int | None = None,
) -> dict[float, np.ndarray]:
    """仅对 AR 深度夹层区间时间点批量渲染指定深度通道（如 'back' 后景层）透明 BGRA 帧。"""
    if not ar_intervals:
        return {}
    sub_times = [float(t) for t in times if _in_intervals(float(t), ar_intervals)]
    if not sub_times:
        return {}
    frames = render_graphics_frames(
        storyboard,
        sub_times,
        use_cache=False,
        stage_html_path=stage_html_path,
        transparent_intervals=ar_intervals,
        base_dir=base_dir,
        workers=workers,
        force_depth_pass=depth_pass,
    )
    try:
        return {round(t, 4): frame for t, frame in zip(sub_times, frames)}
    finally:
        frames.close()


def render_stage_fg_frames(
    storyboard: dict[str, Any],
    times: Sequence[float],
    intervals: Sequence[tuple[float, float]],
    stage_html_path: Path | None = None,
    base_dir: Path | None = None,
    workers: int | None = None,
) -> dict[float, np.ndarray]:
    """仅对 media_sandwich 区间批量渲染前景排版层（stage_fg）透明 BGRA 帧（契约 X2）。"""
    if not intervals:
        return {}
    sub_times = [float(t) for t in times if _in_intervals(float(t), intervals)]
    if not sub_times:
        return {}
    frames = render_graphics_frames(
        storyboard,
        sub_times,
        use_cache=True,
        stage_html_path=stage_html_path,
        transparent_intervals=intervals,
        base_dir=base_dir,
        workers=workers,
        force_depth_pass="stage_fg",
    )
    try:
        return {round(t, 4): frame for t, frame in zip(sub_times, frames)}
    finally:
        frames.close()
