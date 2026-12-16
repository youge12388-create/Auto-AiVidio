"""素材色温主色分析 + AI 原创概念视觉样帧对比预演器（零固定皮肤/零模板束缚）。

核心职责：
1. 分析本片真实口播文案、真人出镜帧与自有/实拍素材，提取真实色彩主调、明暗倾向与氛围锚点，
   帮助 AI 从真实素材与内容本身生长出原创视觉世界观（而非硬套预设主题色板）；
2. 将 AI 为本项目原创设计的 2-3 套截然不同的概念样帧（独立 HTML 文件或内联 HTML）
   渲染成高清画面并拼合为单张对比预演图 `output/style_preview.jpg`，交由用户拍板后再展开全片创作。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

from .config import DEFAULT_FONT_PATH, resolve_canvas_size
from .graphics import _CHROME_ARGS
from .media import IMAGE_EXTS, VIDEO_EXTS


def _imread_unicode(path: Path) -> np.ndarray | None:
    try:
        raw = np.fromfile(str(path), dtype=np.uint8)
        if raw.size == 0:
            return None
        return cv2.imdecode(raw, cv2.IMREAD_COLOR)
    except Exception:
        return None


def _bgr_to_hex(bgr: tuple[int, int, int] | np.ndarray) -> str:
    b, g, r = int(bgr[0]), int(bgr[1]), int(bgr[2])
    return f"#{r:02X}{g:02X}{b:02X}"


def _sample_video_mid_frame(video_path: Path) -> np.ndarray | None:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return None
    try:
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if total > 2:
            cap.set(cv2.CAP_PROP_POS_FRAMES, total // 2)
        ok, frame = cap.read()
        return frame if ok and frame is not None else None
    finally:
        cap.release()


def _extract_image_color_stats(img_bgr: np.ndarray, k: int = 4) -> dict[str, Any]:
    small = cv2.resize(img_bgr, (160, 90), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    mean_v = float(np.mean(hsv[:, :, 2])) / 255.0
    mean_s = float(np.mean(hsv[:, :, 1])) / 255.0
    mean_b, mean_g, mean_r = [float(x) for x in np.mean(small.reshape(-1, 3), axis=0)]
    warmth = "暖调" if (mean_r - mean_b) > 14 else ("冷调" if (mean_b - mean_r) > 14 else "中性色温")
    luminance_mood = "暗调高对比" if mean_v < 0.36 else ("明亮通透" if mean_v > 0.64 else "均衡中灰调")

    pixels = small.reshape(-1, 3).astype(np.float32)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 16, 1.0)
    k_eff = max(2, min(int(k), len(pixels)))
    _, labels, centers = cv2.kmeans(pixels, k_eff, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(labels.flatten(), minlength=k_eff)
    order = np.argsort(-counts)
    swatches = [
        {
            "hex": _bgr_to_hex(centers[idx]),
            "ratio": round(float(counts[idx]) / float(len(pixels)), 3),
        }
        for idx in order
    ]
    return {
        "warmth": warmth,
        "luminance_mood": luminance_mood,
        "mean_brightness": round(mean_v, 3),
        "mean_saturation": round(mean_s, 3),
        "dominant_colors": swatches,
    }


def _project_no_presenter(proj: Path) -> bool:
    """从 probe.json / tts_timing.json / storyboard.json 读取纯配音无出镜标记。"""
    for name in ("probe.json", "tts_timing.json"):
        fp = proj / name
        if not fp.is_file():
            continue
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("no_presenter") is True:
                return True
        except Exception:
            pass
    sb_fp = proj / "storyboard.json"
    if sb_fp.is_file():
        try:
            sb = json.loads(sb_fp.read_text(encoding="utf-8"))
            if isinstance(sb, dict):
                if sb.get("no_presenter") is True:
                    return True
                if isinstance(sb.get("meta"), dict) and sb["meta"].get("no_presenter") is True:
                    return True
        except Exception:
            pass
    return False


def extract_material_palette(project_dir: str | Path) -> dict[str, Any]:
    """扫描项目真实出镜帧、实拍素材与口播字幕，输出供 AI 美术指导参考的真实素材色温档案。"""
    proj = Path(project_dir).resolve()
    out_dir = proj / "output" / "lookdev"
    out_dir.mkdir(parents=True, exist_ok=True)

    no_presenter = _project_no_presenter(proj)
    presenter_stats: dict[str, Any] | None = None
    presenter_note = ""
    if no_presenter:
        presenter_note = "纯配音无出镜，以真实视觉素材与设计合同定调"
    else:
        frame_mid = proj / "frame_mid.jpg"
        cut_mp4 = proj / "cut.mp4"
        if frame_mid.is_file():
            img = _imread_unicode(frame_mid)
            if img is not None:
                presenter_stats = {"source": frame_mid.name, **_extract_image_color_stats(img)}
        elif cut_mp4.is_file():
            img = _sample_video_mid_frame(cut_mp4)
            if img is not None:
                presenter_stats = {"source": cut_mp4.name, **_extract_image_color_stats(img)}

    asset_samples: list[dict[str, Any]] = []
    assets_root = proj / "assets"
    for sub in ("own", "broll", "stock", "receipts"):
        folder = assets_root / sub
        if not folder.is_dir():
            continue
        for fp in sorted(folder.rglob("*")):
            if not fp.is_file() or fp.name.startswith("."):
                continue
            ext = fp.suffix.lower()
            img = None
            if ext in IMAGE_EXTS:
                img = _imread_unicode(fp)
            elif ext in VIDEO_EXTS:
                img = _sample_video_mid_frame(fp)
            if img is not None:
                asset_samples.append({
                    "file": fp.relative_to(proj).as_posix(),
                    "bucket": sub,
                    "width": int(img.shape[1]),
                    "height": int(img.shape[0]),
                    **_extract_image_color_stats(img, k=3),
                })
            if len(asset_samples) >= 8:
                break
        if len(asset_samples) >= 8:
            break

    subtitles_preview: list[str] = []
    sub_path = proj / "subtitles.json"
    if sub_path.is_file():
        try:
            subs = json.loads(sub_path.read_text(encoding="utf-8"))
            subtitles_preview = [str(s.get("text") or "").strip() for s in subs[:12] if isinstance(s, dict) and s.get("text")]
        except Exception:
            pass

    guidance_prefix = (
        f"{presenter_note}，请基于真实口播语境与实拍素材主色，"
        if presenter_note
        else "请基于上述真实口播语境、出镜画面色温与实拍素材主色，"
    )
    report = {
        "project": proj.name,
        "mode": "free_canvas",
        "presenter_color_profile": presenter_stats,
        "presenter_color_profile_note": presenter_note,
        "material_samples": asset_samples,
        "opening_copy_lines": subtitles_preview,
        "art_direction_guidance": (
            "严禁套用任何固定预设模板或默认皮肤色板。"
            + guidance_prefix
            + "原创设计 2-3 套风格鲜明的概念画面 HTML（如 lookdev_concepts/dir_a.html, dir_b.html），"
            "随后运行 render_concept_previews 生成 output/style_preview.jpg 交用户拍板。"
        ),
    }
    manifest_path = out_dir / "material_brief.json"
    manifest_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return {**report, "manifest_path": str(manifest_path)}


def _load_pil_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(DEFAULT_FONT_PATH, size=size)
    except Exception:
        return ImageFont.load_default()


def render_concept_previews(
    project_dir: str | Path,
    concepts: list[str | Path | dict[str, Any]],
    *,
    aspect: str = "16:9",
    time_sec: float = 0.8,
) -> dict[str, Any]:
    """将 AI 原创的 2-3 套自由 HTML 概念画面渲染为高清样帧并拼成对比预演图 output/style_preview.jpg。"""
    proj = Path(project_dir).resolve()
    cw, ch, is_portrait = resolve_canvas_size({"aspect": aspect})
    out_dir = proj / "output"
    lookdev_dir = out_dir / "lookdev"
    lookdev_dir.mkdir(parents=True, exist_ok=True)

    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(concepts, start=1):
        if isinstance(item, (str, Path)):
            p = Path(item)
            if not p.is_absolute():
                p = (proj / p).resolve()
            if not p.is_file():
                raise FileNotFoundError(f"未找到概念样帧 HTML 文件: {p}")
            normalized.append({
                "id": p.stem,
                "title": f"方向 {chr(64 + idx)} · {p.stem}",
                "notes": "",
                "html_path": p,
                "html_code": None,
            })
        elif isinstance(item, dict):
            hp = item.get("html_path") or item.get("html")
            p_obj: Path | None = None
            if hp:
                p_obj = Path(str(hp))
                if not p_obj.is_absolute():
                    p_obj = (proj / p_obj).resolve()
            code = item.get("html_code")
            if p_obj is None and not code:
                raise ValueError(f"第 {idx} 个概念缺少 html_path 或 html_code")
            normalized.append({
                "id": str(item.get("id") or f"dir_{idx}"),
                "title": str(item.get("title") or f"方向 {chr(64 + idx)}"),
                "notes": str(item.get("notes") or ""),
                "html_path": p_obj,
                "html_code": str(code) if code else None,
            })

    if not normalized:
        raise ValueError("请至少提供 1 个原创概念 HTML 页面进行预演渲染")

    rendered_cards: list[dict[str, Any]] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True, args=_CHROME_ARGS)
        try:
            page = browser.new_page(viewport={"width": cw, "height": ch}, device_scale_factor=1)
            for idx, item in enumerate(normalized, start=1):
                if item["html_path"] is not None:
                    page.goto(item["html_path"].as_uri(), wait_until="load")
                else:
                    page.set_content(item["html_code"], wait_until="load")
                page.evaluate("() => document.fonts.ready")
                page.evaluate(
                    """(t) => {
                      if (typeof window.renderAt === "function") window.renderAt(t);
                      else if (typeof window.seekTo === "function") window.seekTo(t);
                      else if (typeof window.setTime === "function") window.setTime(t);
                    }""",
                    float(time_sec),
                )
                out_png = lookdev_dir / f"concept_{idx:02d}_{item['id']}.png"
                page.screenshot(path=str(out_png), type="png")
                rendered_cards.append({
                    "id": item["id"],
                    "title": item["title"],
                    "notes": item["notes"],
                    "png": str(out_png),
                })
        finally:
            browser.close()

    # 拼合为干净的一图对比板 output/style_preview.jpg
    n = len(rendered_cards)
    cols = min(3, n) if is_portrait else min(2, n)
    rows = (n + cols - 1) // cols
    tile_w, tile_h = (420, 746) if is_portrait else (840, 472)
    pad = 24
    head_h = 54
    banner_h = 68
    canvas_w_out = cols * tile_w + (cols + 1) * pad
    canvas_h_out = banner_h + rows * (tile_h + head_h) + (rows + 1) * pad

    board = Image.new("RGB", (canvas_w_out, canvas_h_out), (15, 16, 20))
    draw = ImageDraw.Draw(board)
    f_banner = _load_pil_font(26)
    f_title = _load_pil_font(22)
    f_note = _load_pil_font(15)

    draw.text(
        (pad, 20),
        f"原创视觉方向预演对比 · {proj.name}（零模板自由画布）",
        fill=(244, 244, 248),
        font=f_banner,
    )

    for i, card in enumerate(rendered_cards):
        r = i // cols
        c = i % cols
        x0 = pad + c * (tile_w + pad)
        y0 = banner_h + pad + r * (tile_h + head_h + pad)
        draw.text((x0 + 4, y0 + 4), card["title"][:44], fill=(248, 250, 252), font=f_title)
        if card["notes"]:
            draw.text((x0 + 4, y0 + 31), card["notes"][:64], fill=(161, 161, 170), font=f_note)
        im = Image.open(card["png"]).convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        board.paste(im, (x0, y0 + head_h))
        draw.rectangle([x0, y0 + head_h, x0 + tile_w - 1, y0 + head_h + tile_h - 1], outline=(52, 56, 68), width=2)

    preview_jpg = out_dir / "style_preview.jpg"
    board.save(str(preview_jpg), quality=92)

    manifest = {
        "project": proj.name,
        "aspect": aspect,
        "style_preview_jpg": str(preview_jpg),
        "concepts": rendered_cards,
    }
    (lookdev_dir / "lookdev_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest
