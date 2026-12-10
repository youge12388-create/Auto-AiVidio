"""零模板自由画布引擎专项测试（验证纯透明裸画布、自由 scenes.js / 单幕独立 HTML、SVG/Canvas 确定性动画与完整审片接触表）。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from koubo import config, graphics, lookdev, media, qa, scaffold  # noqa: E402


class FreeCanvasEngineTests(unittest.TestCase):
    def test_legacy_template_and_theme_files_removed(self) -> None:
        self.assertEqual(config.STAGE_HTML_PATH.name, "canvas_stage.html")
        self.assertEqual(config.TOP_BAR_HEIGHT, 0)
        self.assertTrue(config.STAGE_HTML_PATH.is_file())
        self.assertTrue((ROOT_DIR / "templates" / "canvas_kit.js").is_file())
        for removed in (
            ROOT_DIR / "templates" / "stage.html",
            ROOT_DIR / "templates" / "motion_grammar.js",
            ROOT_DIR / "templates" / "koubo_3d.js",
            ROOT_DIR / "src" / "koubo" / "themes.py",
            ROOT_DIR / "src" / "koubo" / "primitives.py",
            ROOT_DIR / "src" / "koubo" / "schema.py",
            ROOT_DIR / "src" / "koubo" / "visual_library.py",
            ROOT_DIR / "src" / "koubo" / "atlas.py",
        ):
            self.assertFalse(removed.exists(), f"旧模板文件未彻底拆除: {removed}")

    def test_blank_canvas_is_purely_transparent_without_default_bg_or_topbar(self) -> None:
        sb = {"meta": {"width": 640, "height": 360, "fps": 30}, "scenes": []}
        frames = list(
            graphics.render_graphics_frames(
                sb,
                [0.5],
                use_cache=False,
                transparent_intervals=[(0.0, 2.0)],
            )
        )
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].shape, (360, 640, 4))
        # 空自由画布在透明通道下应 100% 全透明，无任何强加底色或顶栏像素
        self.assertEqual(int(frames[0][:, :, 3].max()), 0)

    def test_scenes_js_svg_canvas_and_standalone_html_scene_all_render_deterministically(self) -> None:
        with tempfile.TemporaryDirectory(prefix="koubo_free_canvas_") as td:
            proj = Path(td)
            (proj / "scenes").mkdir()
            # 单幕独立 HTML 自由页面（通过 window.renderAt(localT) 锁帧驱动）
            (proj / "scenes" / "s02_standalone.html").write_text(
                """<!doctype html><html><body style="margin:0;width:960px;height:540px;overflow:hidden;background:#F4EFE6;">
                <div id="bar" style="position:absolute;left:80px;top:220px;height:96px;width:40px;background:#B91C1C;border-radius:12px;"></div>
                <script>
                  window.renderAt = function(localT) {
                    const p = Math.max(0, Math.min(1, localT / 1.5));
                    document.getElementById("bar").style.width = (80 + p * 680).toFixed(1) + "px";
                  };
                </script></body></html>""",
                encoding="utf-8",
            )
            # 项目自由代码：第 1 幕用 SVG + Canvas 2D，第 3 幕用透明叠层
            (proj / "scenes.js").write_text(
                """
                const KC = window.KouboCanvas;
                KC.defineScene("s01_editorial_svg", (ctx) => {
                  const p = KC.math.spring(ctx.localT, { stiffness: 220, damping: 18 });
                  const root = KC.el("div", {
                    style: {
                      position: "absolute", inset: "0",
                      background: "radial-gradient(circle at 22% 28%, #1E293B 0%, #090D16 70%)",
                      color: "#F8FAFC", padding: "64px"
                    }
                  });
                  const svgEl = KC.svg("svg", { width: "800", height: "260", viewBox: "0 0 800 260" },
                    KC.svg("path", {
                      d: "M 20 220 C 200 40, 420 240, 760 40",
                      fill: "none", stroke: "#F59E0B", "stroke-width": "8",
                      "stroke-dasharray": "900",
                      "stroke-dashoffset": ((1 - Math.min(1, p)) * 900).toFixed(1),
                    })
                  );
                  root.appendChild(svgEl);
                  return root;
                });
                KC.defineScene("s03_overlay_tag", (ctx) => {
                  return KC.el("div", {
                    style: {
                      position: "absolute", left: "60px", top: "48px",
                      padding: "14px 28px", borderRadius: "999px",
                      background: "#10B981", color: "#052E16", fontWeight: "800", fontSize: "28px"
                    },
                    text: "TRANSPARENT OVERLAY"
                  });
                });
                """,
                encoding="utf-8",
            )
            sb = {
                "meta": {"width": 960, "height": 540, "fps": 30, "no_presenter": True},
                "scenes": [
                    {"id": "s01", "renderer": "s01_editorial_svg", "start": 0.0, "end": 2.0},
                    {"id": "s02", "html": "scenes/s02_standalone.html", "start": 2.0, "end": 4.0},
                    {"id": "s03", "renderer": "s03_overlay_tag", "start": 4.0, "end": 6.0, "layer": "over_person"},
                ],
            }
            frames = list(
                graphics.render_graphics_frames(
                    sb,
                    [0.05, 0.90, 2.10, 3.40, 4.50],
                    use_cache=False,
                    transparent_intervals=[(4.0, 6.0)],
                    base_dir=proj,
                )
            )
            self.assertEqual(len(frames), 5)
            # s01 SVG 路径动画产生明显变化
            diff_s01 = float(np.mean(np.abs(frames[1].astype(np.float32) - frames[0].astype(np.float32))))
            self.assertGreater(diff_s01, 0.4)
            # s02 单幕独立 HTML 锁帧推进，且暖纸底色与 s01 深海底色完全不同
            diff_s02 = float(np.mean(np.abs(frames[3].astype(np.float32) - frames[2].astype(np.float32))))
            self.assertGreater(diff_s02, 5.0)
            self.assertGreater(float(frames[2][10, 10].mean()), 220.0)  # 暖纸底
            # s03 透明叠层既有前景像素又有透明底
            self.assertEqual(frames[4].shape, (540, 960, 4))
            self.assertGreater(int((frames[4][:, :, 3] > 200).sum()), 1000)
            self.assertGreater(int((frames[4][:, :, 3] == 0).sum()), 100000)

    def test_custom_palette_and_contact_sheet_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory(prefix="koubo_free_e2e_") as td:
            proj = Path(td)
            own = proj / "assets" / "own"
            own.mkdir(parents=True)
            img_p = own / "real_shot.jpg"
            Image.new("RGB", (1280, 720), (36, 92, 118)).save(img_p, quality=92)
            (proj / "subtitles.json").write_text(
                json.dumps(
                    [
                        {"start": 0.0, "end": 3.0, "text": "彻底拆掉死板模板后每一幕都能按文案生长"},
                        {"start": 3.0, "end": 6.0, "text": "高清实拍与原创视觉自由融合不套壳"},
                    ],
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            # 1. 素材色温档案提取
            mat = lookdev.extract_material_palette(proj)
            self.assertEqual(len(mat["material_samples"]), 1)

            # 2. 零模板纯时间轴骨架
            sc = scaffold.generate_scaffold(proj, pacing="rich", no_presenter=True, overwrite_scenes_js=True)
            self.assertGreaterEqual(sc["scenes_count"], 1)
            self.assertTrue((proj / "scenes.js").is_file())

            # 3. 写原创自由配色并过审片与接触表
            sb = json.loads((proj / "storyboard.json").read_text(encoding="utf-8"))
            sb["meta"]["art_direction"] = "胶片暗绿 × 暖米纸张杂志感"
            sb["meta"]["palette"] = {"bg": "#111A17", "ink": "#F4EFE6", "accent": "#E07A5F"}
            sb["meta"]["subtitle"] = {"style": "capsule_dark", "accent_color": "#E07A5F"}
            sb["meta"].pop("_needs_polish", None)
            for s in sb["scenes"]:
                s.pop("_needs_polish", None)
            for k in list((sb["meta"].get("visual_reviews") or {}).keys()):
                sb["meta"]["visual_reviews"][k] = {"score": 5, "note": "实拍色调干净贴题"}
            (proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False, indent=2), encoding="utf-8")

            # 验证画框令牌尊重 meta.palette（无紫模板残留）
            tok = media._get_theme_tokens("free", "dark", sb["meta"]["palette"])
            self.assertEqual(tok["accent"], "#E07A5F")
            self.assertEqual(tok["bg"], "#111A17")

            rep = qa.run_qa_audit(proj, mode="plan", strict=False)
            self.assertEqual(rep["fail_count"], 0, [c for c in rep["checks"] if c["severity"] == "fail"])
            cs = qa.generate_contact_sheet(proj, from_final=False, compact=True)
            self.assertTrue(Path(cs["contact_sheet_jpg"]).is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
