"""性能优化后的像素等价性、浏览器 DOM 缓存正确性与 Vibe 合成回归测试。"""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from koubo import compose, graphics, media  # noqa: E402
from koubo.config import resolve_ffmpeg_binaries  # noqa: E402


def _ref_dim_and_vignette(
    frame_bgr: np.ndarray,
    dim: float,
    vignette: bool,
    blur_sigma: float = 0.0,
    desaturate: float = 0.0,
    tint_mode: str = "none",
    frost_opacity: float = 0.72,
    frost_bgr: tuple[int, int, int] = (255, 255, 255),
) -> np.ndarray:
    work = frame_bgr
    h, w = work.shape[:2]
    if blur_sigma > 0.25 and w >= 32 and h >= 32:
        down = 6
        sw, sh = max(8, w // down), max(8, h // down)
        small = cv2.resize(work, (sw, sh), interpolation=cv2.INTER_AREA)
        small = cv2.GaussianBlur(small, (0, 0), max(0.6, blur_sigma / down))
        work = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
    out = work.astype(np.float32)
    if desaturate > 0.01:
        luma = (0.114 * out[:, :, 0] + 0.587 * out[:, :, 1] + 0.299 * out[:, :, 2])[:, :, None]
        ds = min(0.85, max(0.0, desaturate))
        out = out * (1.0 - ds) + luma * ds
    if tint_mode == "light_frost":
        fo = min(0.92, max(0.45, frost_opacity))
        veil = np.array(frost_bgr, dtype=np.float32)[None, None, :]
        out = out * (1.0 - fo) + veil * fo
    elif dim > 0.005:
        out *= 1.0 - min(0.92, max(0.0, dim))
    if vignette:
        yy = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
        xx = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
        dist2 = xx * xx + yy * yy
        vig = (
            np.clip(1.0 - 0.10 * dist2, 0.86, 1.0)[:, :, None]
            if tint_mode == "light_frost"
            else np.clip(1.0 - 0.36 * dist2, 0.44, 1.0)[:, :, None]
        )
        out *= vig
    return np.clip(out, 0, 255).astype(np.uint8)


def _ref_blend_stage_over_bg(bg_bgr: np.ndarray, gfx_frame: np.ndarray) -> np.ndarray:
    fg = gfx_frame[:, :, :3].astype(np.float32)
    alpha = gfx_frame[:, :, 3:4].astype(np.float32) / 255.0
    out = bg_bgr.astype(np.float32) * (1.0 - alpha) + fg * alpha
    return np.clip(out, 0, 255).astype(np.uint8)


class RenderPerformanceTest(unittest.TestCase):
    def test_dim_and_vignette_pixel_equivalence(self) -> None:
        rng = np.random.default_rng(101)
        frame = rng.integers(0, 256, (360, 640, 3), dtype=np.uint8)
        for kwargs in (
            {"dim": 0.68, "vignette": True, "blur_sigma": 14.0, "desaturate": 0.30, "tint_mode": "none"},
            {"dim": 0.0, "vignette": True, "blur_sigma": 12.0, "desaturate": 0.25, "tint_mode": "light_frost", "frost_opacity": 0.72},
            {"dim": 0.45, "vignette": True, "blur_sigma": 0.0, "desaturate": 0.35, "tint_mode": "none"},
        ):
            ref = _ref_dim_and_vignette(frame, **kwargs)
            got = media._apply_dim_and_vignette(frame, **kwargs)
            diff = np.abs(ref.astype(np.int16) - got.astype(np.int16))
            self.assertLess(float(np.mean(diff)), 1.0, f"平均误差过大: {kwargs}")
            self.assertLessEqual(int(np.max(diff)), 2, f"最大误差超过 2: {kwargs}")

    def test_blend_stage_over_bg_equivalence_and_cache(self) -> None:
        rng = np.random.default_rng(202)
        bg1 = rng.integers(0, 256, (360, 640, 3), dtype=np.uint8)
        bg2 = rng.integers(0, 256, (360, 640, 3), dtype=np.uint8)

        # 全透明帧
        empty_bgra = np.zeros((360, 640, 4), dtype=np.uint8)
        out_empty = compose._blend_stage_over_bg(bg1, empty_bgra)
        self.assertTrue(np.array_equal(out_empty, bg1))

        # 局部半透明 ROI + 连续相同 BGRA 缓存命中不同底图
        fg_bgra = np.zeros((360, 640, 4), dtype=np.uint8)
        fg_bgra[40:240, 80:480, :3] = rng.integers(0, 256, (200, 400, 3), dtype=np.uint8)
        fg_bgra[40:240, 80:480, 3] = rng.integers(1, 256, (200, 400), dtype=np.uint8)

        out1 = compose._blend_stage_over_bg(bg1, fg_bgra)
        ref1 = _ref_blend_stage_over_bg(bg1, fg_bgra)
        self.assertLessEqual(int(np.max(np.abs(out1.astype(np.int16) - ref1.astype(np.int16)))), 1)

        out2 = compose._blend_stage_over_bg(bg2, fg_bgra)
        ref2 = _ref_blend_stage_over_bg(bg2, fg_bgra)
        self.assertLessEqual(int(np.max(np.abs(out2.astype(np.int16) - ref2.astype(np.int16)))), 1)

    def test_render_photo_subpixel_contain_and_cover_equivalence(self) -> None:
        arr = np.zeros((720, 1280, 3), dtype=np.uint8)
        arr[:, :] = (30, 80, 140)
        cv2.rectangle(arr, (220, 120), (1060, 600), (240, 210, 80), 10)
        cv2.line(arr, (0, 0), (1279, 719), (255, 255, 255), 5)
        pil_im = Image.fromarray(arr)

        for fit in ("contain", "cover"):
            f0 = media.render_photo_subpixel(pil_im, 640, 360, elapsed_sec=0.0, rate_per_sec=0.015, fit=fit)
            f2 = media.render_photo_subpixel(pil_im, 640, 360, elapsed_sec=2.0, rate_per_sec=0.015, fit=fit)
            f_fast = media.render_photo_subpixel(pil_im, 640, 360, elapsed_sec=2.0, rate_per_sec=0.25, fit=fit)
            f_cap = media.render_photo_subpixel(pil_im, 640, 360, elapsed_sec=2.0, rate_per_sec=media.MAX_KEN_BURNS_RATE, fit=fit)
            self.assertEqual(f0.shape, (360, 640, 3))
            self.assertEqual(f2.shape, (360, 640, 3))
            self.assertGreater(float(np.mean(np.abs(f2.astype(np.float32) - f0.astype(np.float32)))), 0.5)
            self.assertTrue(np.array_equal(f_fast, f_cap))

    def test_composite_person_modes_integrity(self) -> None:
        rng = np.random.default_rng(303)
        base = rng.integers(20, 220, (360, 640, 3), dtype=np.uint8)
        src = rng.integers(10, 240, (360, 640, 3), dtype=np.uint8)
        mc = compose._MaskCache()
        face = {"cx": 0.5, "cy": 0.4, "size": 0.5}

        for kf in (
            {"mode": "full", "layout": "card", "align": "left", "height": 260},
            {"mode": "pip", "slot": "bottom-left", "shape": "circle", "size": 120},
            {"mode": "full"},
        ):
            canvas = base.copy()
            st = compose._compute_kf_state(kf, 640, 360, 640, 360, face)
            compose._composite_person(canvas, src, st, mc)
            self.assertEqual(canvas.shape, (360, 640, 3))
            self.assertGreater(float(np.mean(np.abs(canvas.astype(np.float32) - base.astype(np.float32)))), 1.0)

        # 半透明过渡路径
        canvas_half = base.copy()
        st_half = compose._compute_kf_state({"mode": "pip", "slot": "bottom-right", "size": 120}, 640, 360, 640, 360, face)
        st_half["alpha_weight"] = 0.5
        compose._composite_person(canvas_half, src, st_half, mc)
        self.assertGreater(float(np.mean(np.abs(canvas_half.astype(np.float32) - base.astype(np.float32)))), 0.5)

    def test_dom_cache_and_stage_fg_consistency(self) -> None:
        with tempfile.TemporaryDirectory(prefix="koubo_perf_dom_") as td:
            proj = Path(td)
            (proj / "scenes.js").write_text(
                """
                window.KouboCanvas.defineScene("free_sandwich_demo", function (ctx) {
                  const p = ctx.math.easeOutCubic(ctx.math.clamp(ctx.localT / 0.5, 0, 1));
                  if (ctx.pass === "stage_fg") {
                    const mb = ctx.mediaBox || { x1: 340, y0: 60 };
                    return ctx.el("div", {
                      style: {
                        position: "absolute", left: (mb.x1 + 20) + "px", top: mb.y0 + "px",
                        padding: "14px 20px", borderRadius: "12px", background: "#111827",
                        color: "#F8FAFC", fontSize: "24px", fontWeight: "700",
                        opacity: p.toFixed(3),
                      },
                      text: ctx.data.title || "稳定展示期一致",
                    });
                  }
                  const dx = ((1 - p) * 160).toFixed(1);
                  return ctx.el("div", {
                    style: {
                      position: "absolute", inset: "0", background: "#F5F2EB",
                    }
                  }, ctx.el("div", {
                    style: {
                      position: "absolute", left: "380px", top: "90px", width: "200px", height: "160px",
                      background: "#1E293B", borderRadius: "16px",
                      transform: `translateX(${dx}px)`,
                    }
                  }));
                });
                """,
                encoding="utf-8",
            )
            sb = {
                "meta": {"width": 640, "height": 360, "fps": 30},
                "chapters": [{"name": "测试", "start": 0.0}],
                "_media_layout": {
                    "c1": {
                        "start": 0.0,
                        "end": 3.0,
                        "layout": "framed_left",
                        "frame": "monitor",
                        "radius": 12,
                        "keys": [{"t": 0.0, "box": [40, 60, 340, 240], "inner": [40, 60, 340, 240]}],
                    }
                },
                "scenes": [
                    {
                        "id": "s1",
                        "renderer": "free_sandwich_demo",
                        "start": 0.0,
                        "end": 3.0,
                        "layer": "media_sandwich",
                        "data": {"title": "稳定展示期一致"},
                    }
                ],
            }
            # 0.05s（刚入场）-> 1.5s（稳定展示期）-> 2.2s（同一稳定展示期）
            times = [0.05, 1.50, 2.20]
            f_cached = list(
                graphics.render_graphics_frames(
                    sb, times, use_cache=True, base_dir=proj, stage_bg_intervals=[(0.0, 3.0)]
                )
            )
            f_nocache = list(
                graphics.render_graphics_frames(
                    sb, times, use_cache=False, base_dir=proj, stage_bg_intervals=[(0.0, 3.0)]
                )
            )
            self.assertEqual(len(f_cached), 3)
            # 动态入场帧与稳定帧必须明显不同（绝不误冻结），稳定期内两帧完全一致
            self.assertGreater(float(np.mean(np.abs(f_cached[1].astype(np.float32) - f_cached[0].astype(np.float32)))), 0.5)
            self.assertTrue(np.array_equal(f_cached[1], f_cached[2]))
            # 缓存模式与无缓存模式像素等价
            for a, b in zip(f_cached, f_nocache):
                self.assertLess(float(np.mean(np.abs(a.astype(np.float32) - b.astype(np.float32)))), 1.5)

            # stage_fg 透明通道同样不误冻结且像素等价
            fg_cached = graphics.render_stage_fg_frames(sb, times, [(0.0, 3.0)], base_dir=proj)
            self.assertEqual(len(fg_cached), 3)
            self.assertEqual(fg_cached[1.5].shape, (360, 640, 4))
            self.assertGreater(int(np.sum(fg_cached[1.5][:, :, 3] > 200)), 100)

    def test_vibe_over_bgra_and_encoder_probe(self) -> None:
        spec = importlib.util.spec_from_file_location("vibe_mod", ROOT_DIR / "vibe.py")
        assert spec is not None and spec.loader is not None
        vibe_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(vibe_mod)

        rng = np.random.default_rng(404)
        dst = rng.integers(0, 256, (240, 320, 3), dtype=np.uint8)
        src = np.zeros((240, 320, 4), dtype=np.uint8)
        src[30:180, 40:260, :3] = rng.integers(0, 256, (150, 220, 3), dtype=np.uint8)
        src[30:180, 40:260, 3] = rng.integers(1, 256, (150, 220), dtype=np.uint8)

        got = vibe_mod._over_bgra(dst, src)
        ref = _ref_blend_stage_over_bg(dst, src)
        self.assertLessEqual(int(np.max(np.abs(got.astype(np.int16) - ref.astype(np.int16)))), 1)

        ff, _ = resolve_ffmpeg_binaries()
        enc_name, enc_args = compose._resolve_h264_encoder(ff, fast=False)
        self.assertTrue(enc_name)
        self.assertIn("-c:v", enc_args)


if __name__ == "__main__":
    unittest.main(verbosity=2)
