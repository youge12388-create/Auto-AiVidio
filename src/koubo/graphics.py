"""使用 Playwright 调用本机 Chrome 逐帧渲染动态图形模板（支持按需透明背景叠层）。"""

from __future__ import annotations

import time
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from playwright.sync_api import sync_playwright

from .config import DEFAULT_HEIGHT, DEFAULT_WIDTH, STAGE_HTML_PATH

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


def _collect_animated_intervals(
    storyboard: dict[str, Any],
    transparent_intervals: Sequence[tuple[float, float]] | None = None,
) -> list[tuple[float, float]]:
    """收集存在连续帧间动画变化的时间区间，用于静态帧缓存判断。"""
    intervals: list[tuple[float, float]] = []

    for ch in storyboard.get("chapters", []):
        st = float(ch.get("start", 0.0))
        intervals.append((st - 0.1, st + 0.45))

    for kf in storyboard.get("person", []):
        t = float(kf.get("t", 0.0))
        dur = float(kf.get("dur", 0.55))
        intervals.append((t - 0.1, t + dur + 0.2))

    for sw in storyboard.get("theme_switches", []):
        t = float(sw.get("t", 0.0))
        dur = float(sw.get("dur", 0.6))
        intervals.append((t - 0.1, t + dur + 0.2))

    for a, b in transparent_intervals or []:
        intervals.append((a - 0.15, a + 0.25))
        intervals.append((b - 0.25, b + 0.15))

    always_anim_tpls = {
        "pipeline",
        "chapter_bumper",
        "browser_agent",
        "speed_race",
        "counter_equation",
        "radar_to_sheet",
    }

    for sc in storyboard.get("scenes", []):
        st = float(sc.get("start", 0.0))
        ed = float(sc.get("end", 0.0))
        intervals.append((st - 0.1, st + 0.65))
        intervals.append((ed - 0.35, ed + 0.1))

        tpl = sc.get("template", "")
        data = sc.get("data") or {}
        if tpl in always_anim_tpls or sc.get("theme") == "dark" or sc.get("animated") is True:
            intervals.append((st, ed))
            continue

        for key in ("reveal_at", "active_at", "anim_at", "beats", "setup_at", "strike_at", "rows_at", "clicks"):
            val = data.get(key)
            if isinstance(val, list):
                for rt in val:
                    r = float(rt)
                    intervals.append((r - 0.12, r + 0.6))
        if data.get("punch_at") is not None:
            p = float(data["punch_at"])
            intervals.append((p - 0.1, p + 0.60))

    return intervals


def _in_intervals(t: float, intervals: Sequence[tuple[float, float]]) -> bool:
    for a, b in intervals:
        if a <= t <= b:
            return True
    return False


def render_graphics_frames(
    storyboard: dict[str, Any],
    times: Sequence[float],
    use_cache: bool = True,
    stage_html_path: Path | None = None,
    transparent_intervals: Sequence[tuple[float, float]] | None = None,
) -> Iterator[np.ndarray]:
    """按时间点列表依次生成 1920x1080 图形帧（常规段为 BGR，透明叠层段为 BGRA）。"""
    html_path = (
        stage_html_path
        if (stage_html_path is not None and stage_html_path.is_file())
        else STAGE_HTML_PATH
    )
    if not html_path.is_file():
        raise FileNotFoundError(f"找不到模板文件: {html_path}")

    meta = storyboard.get("meta") or {}
    width = int(meta.get("width", DEFAULT_WIDTH))
    height = int(meta.get("height", DEFAULT_HEIGHT))

    trans_iv = list(transparent_intervals or [])
    anim_intervals = _collect_animated_intervals(storyboard, trans_iv) if use_cache else []

    cached_frame: np.ndarray | None = None
    cached_sec: int = -1
    cached_was_static = False
    cached_alpha = False
    cur_alpha_mode = False

    render_count = 0
    cache_hits = 0
    alpha_renders = 0
    t_start = time.perf_counter()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--disable-gpu-sandbox", "--allow-file-access-from-files"],
        )
        try:
            page = browser.new_page(
                viewport={"width": width, "height": height},
                device_scale_factor=1,
            )
            page.goto(html_path.as_uri(), wait_until="load")
            page.evaluate("() => document.fonts.ready")
            if trans_iv:
                page.add_style_tag(content=_TRANSPARENT_CSS)
            page.evaluate("sb => window.loadStoryboard(sb)", storyboard)
            page.evaluate(
                """() => Promise.all(Array.from(document.images).map(img =>
                    img.complete ? Promise.resolve() : new Promise(r => { img.onload = img.onerror = r; })
                ))"""
            )

            for t in times:
                sec = int(t)
                want_alpha = bool(trans_iv) and _in_intervals(t, trans_iv)
                is_static = use_cache and (not _in_intervals(t, anim_intervals))

                if (
                    is_static
                    and cached_frame is not None
                    and cached_was_static
                    and sec == cached_sec
                    and want_alpha == cached_alpha
                ):
                    cache_hits += 1
                    yield cached_frame
                    continue

                if want_alpha != cur_alpha_mode:
                    page.evaluate(
                        "v => document.documentElement.classList.toggle('koubo-bg-transparent', v)",
                        want_alpha,
                    )
                    cur_alpha_mode = want_alpha

                page.evaluate("t => window.renderAt(t)", float(t))
                if want_alpha:
                    png_bytes = page.screenshot(type="png", omit_background=True)
                    arr = np.frombuffer(png_bytes, dtype=np.uint8)
                    frame = cv2.imdecode(arr, cv2.IMREAD_UNCHANGED)
                    if frame is None:
                        raise RuntimeError(f"Chrome 透明 PNG 截图解码失败 (t={t:.3f})")
                    if frame.ndim == 3 and frame.shape[2] == 3:
                        alpha_ch = np.full((frame.shape[0], frame.shape[1], 1), 255, dtype=np.uint8)
                        frame = np.concatenate([frame, alpha_ch], axis=2)
                    alpha_renders += 1
                else:
                    jpg_bytes = page.screenshot(type="jpeg", quality=92)
                    arr = np.frombuffer(jpg_bytes, dtype=np.uint8)
                    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                    if frame is None:
                        raise RuntimeError(f"Chrome 截图解码失败 (t={t:.3f})")

                render_count += 1
                cached_frame = frame
                cached_sec = sec
                cached_was_static = is_static
                cached_alpha = want_alpha
                yield frame
        finally:
            browser.close()

    elapsed = time.perf_counter() - t_start
    total = render_count + cache_hits
    if total > 0:
        eff_fps = total / max(elapsed, 1e-6)
        extra = f"，透明叠层 {alpha_renders} 帧" if alpha_renders else ""
        print(
            f"[graphics] 总请求 {total} 帧（实际截图 {render_count} 帧，缓存命中 {cache_hits} 帧{extra}），"
            f"耗时 {elapsed:.2f}s，等效 {eff_fps:.1f} fps"
        )
