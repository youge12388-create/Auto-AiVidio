"""真实网页证据（Receipts）2× DPI 高清实拍采集模块。

基于仓库已有的 Playwright + 本机 Chrome，以 device_scale_factor=2 拍摄真实网页、
新闻标题、官方定价页、产品界面或指定 DOM 元素，输出超清 PNG 与可追溯 manifest.json。
仅做合规只读实拍，不绕过任何登录墙、付费墙或验证码。
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image
from playwright.sync_api import sync_playwright


def _safe_stem(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_\u4e00-\u9fff-]+", "_", name).strip("_")[:60] or "receipt"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def capture_web_receipt(
    project_dir: str | Path,
    url: str,
    name: str = "receipt",
    viewport_w: int = 1280,
    viewport_h: int = 720,
    scale_factor: float = 2.0,
    selector: str | None = None,
    highlight_selector: str | None = None,
    scroll_y: int = 0,
    full_page: bool = False,
    wait_ms: int = 1200,
    timeout_ms: int = 25000,
) -> dict[str, Any]:
    """以 2× DPI 实拍网页或页面关键元素，落盘到 projects/<name>/assets/receipts/。"""
    proj = Path(project_dir).resolve()
    out_dir = proj / "assets" / "receipts"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_png = out_dir / f"{_safe_stem(name)}.png"

    page_title = ""
    final_url = url
    http_status: int | None = None

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--disable-gpu-sandbox", "--allow-file-access-from-files"],
        )
        try:
            page = browser.new_page(
                viewport={"width": int(viewport_w), "height": int(viewport_h)},
                device_scale_factor=float(scale_factor),
            )
            resp = page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            if resp is not None:
                http_status = resp.status
                if http_status >= 400:
                    raise RuntimeError(f"目标页面返回 HTTP {http_status}: {url}")
            try:
                page.wait_for_load_state("networkidle", timeout=min(8000, timeout_ms))
            except Exception:
                pass
            if wait_ms > 0:
                page.wait_for_timeout(int(wait_ms))

            page_title = page.title()
            final_url = page.url

            if scroll_y > 0:
                page.evaluate("y => window.scrollTo(0, y)", int(scroll_y))
                page.wait_for_timeout(300)

            if highlight_selector:
                page.evaluate(
                    """sel => {
                        const el = document.querySelector(sel);
                        if (el) {
                            el.scrollIntoView({ block: 'center', behavior: 'instant' });
                            el.style.outline = '4px solid #F59E0B';
                            el.style.outlineOffset = '6px';
                            el.style.borderRadius = '8px';
                            el.style.boxShadow = '0 0 0 8px rgba(245, 158, 11, 0.18)';
                        }
                    }""",
                    highlight_selector,
                )
                page.wait_for_timeout(200)

            if selector:
                loc = page.locator(selector).first
                loc.wait_for(state="visible", timeout=8000)
                loc.screenshot(path=str(out_png), type="png")
            else:
                page.screenshot(path=str(out_png), type="png", full_page=bool(full_page))
        finally:
            browser.close()

    with Image.open(out_png) as im:
        img_w, img_h = im.size

    record = {
        "file": str(out_png),
        "rel_path": out_png.relative_to(proj).as_posix(),
        "media_type": "receipt",
        "url": final_url,
        "title": page_title,
        "http_status": http_status,
        "device_scale_factor": float(scale_factor),
        "width": int(img_w),
        "height": int(img_h),
        "selector": selector or "",
        "full_page": bool(full_page),
        "sha256": _sha256_file(out_png),
        "captured_at": dt.datetime.now().isoformat(timespec="seconds"),
    }

    manifest_path = out_dir / "manifest.json"
    existing: list[dict[str, Any]] = []
    if manifest_path.is_file():
        try:
            old = json.loads(manifest_path.read_text(encoding="utf-8"))
            existing = old.get("receipts", []) if isinstance(old, dict) else []
        except Exception:
            existing = []
    existing = [r for r in existing if r.get("file") != record["file"]]
    existing.append(record)
    manifest_path.write_text(
        json.dumps({"receipts": existing}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    record["manifest"] = str(manifest_path)
    return record


def resolve_wiki_topic_url(topic: str, prefer_lang: str = "zh") -> dict[str, str] | None:
    """免 Key 检索中文/英文维基百科词条 URL，用于口播概念/实体的真实权威页面实拍。"""
    clean = topic.strip()
    if not clean:
        return None
    ua = {"User-Agent": "AutoAiVidio/3.0 (https://github.com/local/auto-aividio)"}
    langs = [prefer_lang, "en" if prefer_lang == "zh" else "zh"]
    for lang in langs:
        q = urllib.parse.urlencode(
            {
                "action": "query",
                "format": "json",
                "list": "search",
                "srsearch": clean,
                "srlimit": "3",
            }
        )
        api_url = f"https://{lang}.wikipedia.org/w/api.php?{q}"
        try:
            req = urllib.request.Request(api_url, headers=ua)
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
            hits = ((data.get("query") or {}).get("search") or [])
            if hits:
                title = str(hits[0].get("title") or "").strip()
                if title:
                    encoded = urllib.parse.quote(title.replace(" ", "_"))
                    page_url = (
                        f"https://zh.wikipedia.org/zh-cn/{encoded}"
                        if lang == "zh"
                        else f"https://en.wikipedia.org/wiki/{encoded}"
                    )
                    return {"title": title, "url": page_url, "lang": lang}
        except Exception:
            continue
    return None


def capture_topic_receipt(
    project_dir: str | Path,
    topic: str,
    name: str | None = None,
    prefer_lang: str = "zh",
    viewport_w: int = 1280,
    viewport_h: int = 760,
    scale_factor: float = 2.0,
) -> dict[str, Any]:
    """根据口播内容中的概念/品牌/实体词自动检索百科词条并输出 2× DPI 高亮证据截图。"""
    resolved = resolve_wiki_topic_url(topic, prefer_lang=prefer_lang)
    if not resolved:
        raise RuntimeError(f"未能为主题词 {topic!r} 匹配到公开百科词条页面")
    stem = name or f"topic_{_safe_stem(topic)}"
    return capture_web_receipt(
        project_dir=project_dir,
        url=resolved["url"],
        name=stem,
        viewport_w=viewport_w,
        viewport_h=viewport_h,
        scale_factor=scale_factor,
        highlight_selector="#mw-content-text .mw-parser-output > p:not(.mw-empty-elt)",
        wait_ms=900,
    )
