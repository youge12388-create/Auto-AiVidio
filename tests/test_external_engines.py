"""Tests for external engines: FredTalk catalog bridge, offline Lottie frame-locked player,
external HTML lockstep renderer, and Manim Community bridge.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from koubo.config import STAGE_HTML_PATH
from koubo.ext_engines import (
    LOTTIE_PLAYER_PATH,
    inline_storyboard_lottie_assets,
    list_external_engines,
    render_external_html_clip,
    search_fredtalk_catalog,
)

# Minimal valid Bodymovin/Lottie JSON: an amber circle sliding horizontally from x=80 to x=320 over 60 frames @ 30fps
_SAMPLE_LOTTIE: dict = {
    "v": "5.12.2",
    "fr": 30,
    "ip": 0,
    "op": 60,
    "w": 400,
    "h": 400,
    "nm": "sliding_dot",
    "ddd": 0,
    "assets": [],
    "layers": [
        {
            "ddd": 0,
            "ind": 1,
            "ty": 4,
            "nm": "Dot",
            "sr": 1,
            "ks": {
                "o": {"a": 0, "k": 100},
                "r": {"a": 0, "k": 0},
                "p": {
                    "a": 1,
                    "k": [
                        {"t": 0, "s": [80, 200, 0], "e": [320, 200, 0], "i": {"x": 0.5, "y": 1}, "o": {"x": 0.5, "y": 0}},
                        {"t": 60, "s": [320, 200, 0]},
                    ],
                },
                "a": {"a": 0, "k": [0, 0, 0]},
                "s": {"a": 0, "k": [100, 100, 100]},
            },
            "shapes": [
                {
                    "ty": "gr",
                    "it": [
                        {"ty": "el", "p": {"a": 0, "k": [0, 0]}, "s": {"a": 0, "k": [110, 110]}},
                        {"ty": "fl", "c": {"a": 0, "k": [0.91, 0.72, 0.36, 1]}, "o": {"a": 0, "k": 100}},
                        {"ty": "tr", "p": {"a": 0, "k": [0, 0]}, "a": {"a": 0, "k": [0, 0]}, "s": {"a": 0, "k": [100, 100]}, "r": {"a": 0, "k": 0}, "o": {"a": 0, "k": 100}},
                    ],
                }
            ],
            "ip": 0,
            "op": 60,
            "st": 0,
        }
    ],
}


class ExternalEnginesTests(unittest.TestCase):
    def test_inventory_reports_fredtalk_lottie_and_libraries(self) -> None:
        info = list_external_engines()
        self.assertTrue(LOTTIE_PLAYER_PATH.is_file())
        self.assertTrue(info["lottie"]["ready"])
        lib_ids = {x["id"] for x in info["libraries"]}
        self.assertIn("fredtalk", lib_ids)
        self.assertIn("iart-motion-skills", lib_ids)
        self.assertIn("motionmaxxing", lib_ids)
        self.assertIn("vibe-knowledge-video", lib_ids)
        self.assertIn("lottiefiles-motion-design", lib_ids)
        self.assertNotIn("adu-motion-video", info["other_vendor_html_packs"])

    def test_fredtalk_catalog_search_returns_installed_candidates(self) -> None:
        res = search_fredtalk_catalog("两个工具对比", limit=2, access="installed")
        self.assertGreaterEqual(res["returned"], 1)
        first = res["entries"][0]
        self.assertTrue(first["sourceAvailability"]["available"])
        self.assertTrue(first["resolved_source_paths"])
        self.assertTrue(Path(first["resolved_source_paths"][0]).is_file())

    def test_lottie_inlining_and_frame_locked_svg_rendering_in_chrome(self) -> None:
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as td:
            proj = Path(td)
            lj = proj / "anim.json"
            lj.write_text(json.dumps(_SAMPLE_LOTTIE), encoding="utf-8")
            sb_raw = {
                "meta": {"aspect": "16:9", "width": 1280, "height": 720},
                "scenes": [
                    {
                        "id": "lt1",
                        "renderer": "free_lottie_scene",
                        "start": 0.0,
                        "end": 3.0,
                        "data": {
                            "title": "矢量动效锁帧测试",
                            "lottie_src": "anim.json",
                        },
                        "lottie_overlays": [
                            {"id": "ov1", "src": "anim.json", "x": 0.18, "y": 0.25, "w": 140, "h": 140}
                        ],
                    }
                ],
            }
            sb = inline_storyboard_lottie_assets(sb_raw, proj)
            self.assertIn("lottie_data", sb["scenes"][0]["data"])
            self.assertIn("lottie_data", sb["scenes"][0]["lottie_overlays"][0])

            errors: list[str] = []
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-gpu-sandbox"])
                try:
                    page = browser.new_page(viewport={"width": 1280, "height": 720})
                    page.on("pageerror", lambda err: errors.append(str(err)))
                    page.goto(STAGE_HTML_PATH.resolve().as_uri(), wait_until="load")
                    page.add_script_tag(
                        content="""
                        window.KouboCanvas.defineScene("free_lottie_scene", function (ctx) {
                          const root = ctx.el("div", {
                            style: { position: "absolute", inset: "0", background: "#0F1117", display: "flex", alignItems: "center", justifyContent: "center" }
                          });
                          const box = ctx.el("div", { style: { width: "420px", height: "420px" } });
                          const svg = ctx.lottie("main_lt", ctx.data.lottie_data, ctx.localT, { loop: true });
                          if (svg) box.appendChild(svg);
                          root.appendChild(box);
                          return root;
                        });
                        """
                    )
                    self.assertTrue(page.evaluate("() => Boolean(window.lottie && window.KouboLottie && window.KouboCanvas.hasScene('free_lottie_scene'))"))
                    page.evaluate("sb => window.loadStoryboard(sb)", sb)
                    page.evaluate("t => window.renderAt(t)", 0.15)
                    im0 = cv2.imdecode(np.frombuffer(page.screenshot(type="png"), dtype=np.uint8), cv2.IMREAD_COLOR)
                    page.evaluate("t => window.renderAt(t)", 1.50)
                    im1 = cv2.imdecode(np.frombuffer(page.screenshot(type="png"), dtype=np.uint8), cv2.IMREAD_COLOR)
                finally:
                    browser.close()

            self.assertEqual(errors, [])
            diff = float(np.abs(im1.astype(np.float32) - im0.astype(np.float32)).mean())
            self.assertGreater(diff, 0.4, f"Expected frame-locked Lottie motion between t=0.15s and t=1.50s, diff={diff}")

    def test_external_html_lockstep_render_exports_valid_mp4(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            html_fp = root / "ext_demo.html"
            html_fp.write_text(
                """<!doctype html><html><body style="margin:0;background:#111;overflow:hidden;">
                <div id="box" style="position:absolute;top:120px;left:40px;width:120px;height:120px;background:#e8b95b;border-radius:18px;"></div>
                <script>
                  window.renderAt = (t) => {
                    document.getElementById('box').style.left = (40 + t * 240).toFixed(1) + 'px';
                  };
                </script></body></html>""",
                encoding="utf-8",
            )
            out_mp4 = root / "out.mp4"
            res = render_external_html_clip(html_fp, out_mp4, start=0.0, end=0.6, fps=10, width=640, height=360)
            self.assertTrue(out_mp4.is_file())
            self.assertEqual(res["width"], 640)
            self.assertEqual(res["height"], 360)
            self.assertEqual(res["page_errors"], [])


if __name__ == "__main__":
    unittest.main()
