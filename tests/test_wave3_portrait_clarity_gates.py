"""里程碑 3（Wave 3）回归测试：反卡片墙门禁、2×DPI 取证、竖屏 9:16/3:4、清晰度与合成修复。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
for _p in (str(ROOT), str(SRC)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from koubo import acceptance_gate, camera, compose, graphics, matcher, media, qa, receipts, stock  # noqa: E402
from koubo.acceptance_gate import (  # noqa: E402
    _fit_forensics_frame_size,
    _sample_video_frames_for_forensics,
    evaluate_gate4_blind_review,
    run_gate1_static_code_audit,
    run_gates_2_and_3_runtime_audit,
    write_blind_review,
)
from koubo.config import STAGE_HTML_PATH, resolve_canvas_size, resolve_ffmpeg_binaries  # noqa: E402


def _ffmpeg() -> str:
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    return ffmpeg_bin


def _make_video(path: Path, dur: float = 1.0, w: int = 320, h: int = 180) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            _ffmpeg(), "-y", "-v", "error", "-f", "lavfi",
            "-i", f"testsrc2=size={w}x{h}:rate=30:duration={dur}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-an", str(path),
        ],
        check=True,
    )
    return path


def _make_screenshot(path: Path, w: int = 2560, h: int = 1440) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = np.full((h, w, 3), (247, 250, 249), dtype=np.uint8)
    cv2.rectangle(img, (80, 80), (w - 80, h - 80), (255, 255, 255), -1)
    cv2.rectangle(img, (80, 80), (w - 80, h - 80), (205, 214, 222), 4)
    for i in range(3):
        cv2.rectangle(img, (260, 260 + i * 260), (w - 260, 420 + i * 260), (238, 244, 248), -1)
        cv2.putText(img, f"ROW {i + 1} REAL UI TEXT", (300, 370 + i * 260), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (25, 35, 48), 3, cv2.LINE_AA)
    cv2.imwrite(str(path), img)
    return path


def _valid_blind_review() -> dict:
    return {
        "reviewer_role": "independent_critic",
        "dimensions": {
            "restraint_no_slop": {"score": 5, "evidence": "每次动作干脆落定且有超过一秒稳态阅读窗"},
            "focus_and_hierarchy": {"score": 5, "evidence": "单屏唯一焦点，手机小窗直读清晰"},
            "causal_word_sync": {"score": 5, "evidence": "视觉变化精准绑定人声出口点"},
            "craft_and_aesthetics": {"score": 5, "evidence": "柔和投影和高对比排版干净克制"},
            "hook_and_pacing": {"score": 5, "evidence": "首秒建立强钩子，节奏张弛有度"},
            "cleanliness_readability": {"score": 5, "evidence": "零叠字零裁切零页眉装饰"},
        },
        "summary": "干净利落，验收通过",
    }


class Wave3PortraitClarityGatesTest(unittest.TestCase):
    # ── 1. 反卡片墙布局指纹与连续同构告警 ────────────────────────────────
    def test_layout_fingerprint_and_consecutive_card_wall_warn(self) -> None:
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory(prefix="koubo_w3_cards_") as td:
            proj = Path(td) / "cards_proj"
            proj.mkdir(parents=True)
            (proj / "scenes.js").write_text(
                r"""
                (function () {
                  const KC = window.KouboCanvas;
                  const el = KC.el;
                  KC.defineScene("w3_card", function (ctx) {
                    const dark = Boolean(ctx.data && ctx.data.dark);
                    const bg = dark ? "#0B1020" : "#F7FAF9";
                    const cw = Number((ctx.data && ctx.data.w) || 900);
                    const ch = Number((ctx.data && ctx.data.h) || 520);
                    return el("div", { style: { position: "absolute", inset: "0", background: bg } },
                      ...(dark ? [0, 1500].map(x => el("div", {style: {
                        position: "absolute", left: x + "px", top: "280px",
                        width: "420px", height: "520px", background: "#253150"
                      }})) : []),
                      el("div", {
                        className: dark ? "kb-surface-dark-bg" : "kb-surface",
                        style: {
                          position: "absolute", left: ((1920 - cw) / 2) + "px", top: ((1080 - ch) / 2) + "px",
                          width: cw + "px", height: ch + "px", background: dark ? "#141B2D" : "#FFFFFF",
                          display: "flex", alignItems: "center", justifyContent: "center",
                        }
                      }, el("div", { style: { fontSize: "72px", fontWeight: "900", color: dark ? "#FFF" : "#111" } }, "同构居中卡片"))
                    );
                  });
                })();
                """,
                encoding="utf-8",
            )
            scenes = [
                {"id": f"s{i + 1:02d}", "renderer": "w3_card", "start": i * 1.2, "end": (i + 1) * 1.2, "data": {"w": 900, "h": 520}}
                for i in range(4)
            ]
            scenes.append(
                {"id": "s05", "renderer": "w3_card", "start": 4.8, "end": 6.0, "data": {"w": 900, "h": 520, "dark": True}}
            )
            sb = {
                "meta": {"aspect": "16:9", "width": 1920, "height": 1080, "duration": 6.0, "no_presenter": True},
                "scenes": scenes,
            }
            (proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")

            # 真实 Chromium：核验 layoutFingerprint 字段与数值格式
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-gpu-sandbox"])
                try:
                    page = browser.new_page(viewport={"width": 1920, "height": 1080})
                    page.goto(STAGE_HTML_PATH.resolve().as_uri(), wait_until="load")
                    page.add_script_tag(content=(proj / "scenes.js").read_text(encoding="utf-8"))
                    page.evaluate("sb => window.loadStoryboard(sb)", sb)
                    page.evaluate("() => window.__kouboWaitReady()")
                    page.evaluate("t => window.renderAt(t)", 0.6)
                    dom = page.evaluate("() => window.__kouboInspectDom()")
                    fp = dom.get("layoutFingerprint")
                    self.assertIsInstance(fp, dict)
                    self.assertEqual(fp.get("polarity"), "light")
                    self.assertGreaterEqual(int(fp.get("cardCount", 0)), 1)
                    self.assertEqual(fp.get("hasMedia"), False)
                    dr = fp.get("dominantRect")
                    self.assertEqual(len(dr), 4)
                    self.assertAlmostEqual(dr[0], 0.5, delta=0.03)
                    self.assertAlmostEqual(dr[1], 0.5, delta=0.03)
                    for val in dr:
                        self.assertAlmostEqual(val, round(val, 2), places=4)
                    page.evaluate("t => window.renderAt(t)", 5.4)
                    dom_dark = page.evaluate("() => window.__kouboInspectDom()")
                    self.assertEqual(dom_dark["layoutFingerprint"]["polarity"], "dark")
                finally:
                    browser.close()

            # 真实 Chromium + 门禁汇总：连续 4 幕同构居中卡片墙应触发 warn（不误杀）
            g2, _g3 = run_gates_2_and_3_runtime_audit(proj, sb, sample_fps=2.0)
            by_id = {c["id"]: c for c in g2["checks"]}
            self.assertIn("gate2_layout_monotony", by_id)
            warn = by_id["gate2_layout_monotony"]
            self.assertEqual(warn["severity"], "warn")
            self.assertIn("s01", warn["detail"])
            self.assertIn("s04", warn["detail"])
            self.assertIn("卡片墙", warn["detail"])
            self.assertIn("strikeFlip", warn.get("fix_hint", ""))
            self.assertEqual(by_id["gate2_card_density"]["severity"], "warn")
            self.assertIn("s05", by_id["gate2_card_density"]["detail"])
            self.assertNotIn("s01", by_id["gate2_card_density"]["detail"])

    # ── 2. 2× DPI Retina 截图智能缩放 + 绝对显示宽度红线 ─────────────────
    def test_retina_2x_receipt_not_misflagged_but_tiny_stamp_still_blocked(self) -> None:
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory(prefix="koubo_w3_dpr_") as td:
            proj = Path(td) / "dpr_proj"
            proj.mkdir(parents=True)
            _make_screenshot(proj / "assets" / "receipts" / "retina_ui.png", 2560, 1440)
            (proj / "scenes.js").write_text(
                r"""
                (function () {
                  const KC = window.KouboCanvas;
                  const el = KC.el;
                  KC.defineScene("dpr_full", function (ctx) {
                    return el("div", { style: { position: "absolute", inset: "0", background: "#F7FAF9" } },
                      el("img", {
                        src: ctx.resolveAsset("assets/receipts/retina_ui.png"),
                        dataset: { kouboUiMedia: "1" },
                        style: { position: "absolute", left: "0", top: "0", width: "1920px", height: "1080px", objectFit: "cover" }
                      })
                    );
                  });
                  KC.defineScene("dpr_stamp", function (ctx) {
                    return el("div", { style: { position: "absolute", inset: "0", background: "#F7FAF9" } },
                      el("img", {
                        src: ctx.resolveAsset("assets/receipts/retina_ui.png"),
                        dataset: { kouboUiMedia: "1" },
                        style: { position: "absolute", left: "500px", top: "260px", width: "900px", height: "506px", objectFit: "cover" }
                      })
                    );
                  });
                  KC.defineScene("dpr_x1", function (ctx) {
                    return el("div", { style: { position: "absolute", inset: "0", background: "#F7FAF9" } },
                      el("img", {
                        src: ctx.resolveAsset("assets/receipts/retina_ui.png"),
                        dataset: { kouboUiMedia: "1", dpr: "1" },
                        style: { position: "absolute", left: "0", top: "0", width: "1920px", height: "1080px", objectFit: "cover" }
                      })
                    );
                  });
                })();
                """,
                encoding="utf-8",
            )
            sb = {
                "meta": {
                    "aspect": "16:9", "width": 1920, "height": 1080, "duration": 3.0,
                    "base_uri": proj.resolve().as_uri(),
                },
                "scenes": [
                    {"id": "s1", "renderer": "dpr_full", "start": 0.0, "end": 1.0},
                    {"id": "s2", "renderer": "dpr_stamp", "start": 1.0, "end": 2.0},
                    {"id": "s3", "renderer": "dpr_x1", "start": 2.0, "end": 3.0},
                ],
            }
            sb_path = proj / "storyboard.json"
            sb_path.write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")

            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-gpu-sandbox"])
                try:
                    page = browser.new_page(viewport={"width": 1920, "height": 1080})
                    page.goto(STAGE_HTML_PATH.resolve().as_uri(), wait_until="load")
                    page.add_script_tag(content=(proj / "scenes.js").read_text(encoding="utf-8"))
                    page.evaluate("sb => window.loadStoryboard(sb)", sb)
                    page.evaluate("() => window.__kouboWaitReady()")
                    page.evaluate("t => window.renderAt(t)", 0.5)
                    page.evaluate("""() => Promise.all(Array.from(document.images).map(img => img.complete ? (img.decode ? img.decode().catch(() => {}) : Promise.resolve()) : new Promise(r => { img.onload = img.onerror = r; })))""")
                    d_full = page.evaluate("() => window.__kouboInspectDom()")
                    self.assertEqual(d_full["ui_focus"]["raw_unfocused_ui_imgs"], [])

                    page.evaluate("t => window.renderAt(t)", 1.5)
                    page.evaluate("""() => Promise.all(Array.from(document.images).map(img => img.complete ? (img.decode ? img.decode().catch(() => {}) : Promise.resolve()) : new Promise(r => { img.onload = img.onerror = r; })))""")
                    d_stamp = page.evaluate("() => window.__kouboInspectDom()")
                    bad_stamp = d_stamp["ui_focus"]["raw_unfocused_ui_imgs"]
                    self.assertTrue(bad_stamp, "整屏 UI 缩成邮票（宽 900 < 1920*0.55）仍必须报错")
                    self.assertEqual(bad_stamp[0]["mediaTag"], "img")

                    page.evaluate("t => window.renderAt(t)", 2.5)
                    page.evaluate("""() => Promise.all(Array.from(document.images).map(img => img.complete ? (img.decode ? img.decode().catch(() => {}) : Promise.resolve()) : new Promise(r => { img.onload = img.onerror = r; })))""")
                    d_x1 = page.evaluate("() => window.__kouboInspectDom()")
                    self.assertTrue(d_x1["ui_focus"]["raw_unfocused_ui_imgs"], "data-dpr=1 时应按真实 1x 有效倍率识别模糊")
                finally:
                    browser.close()

            # receipts.py 元数据/清单记录 device_scale_factor（此处仅校验已有落盘契约字段）
            self.assertIn('"device_scale_factor"', (SRC / "koubo" / "receipts.py").read_text(encoding="utf-8"))

    # ── 3. new_components 词边界校验 + blind_review visual_hash ──────────
    def test_new_components_boundary_and_blind_review_visual_hash(self) -> None:
        with tempfile.TemporaryDirectory(prefix="koubo_w3_components_") as td:
            proj = Path(td) / "comp_proj"
            proj.mkdir(parents=True)
            (proj / "scenes.js").write_text(
                r"""
                (function () {
                  const KC = window.KouboCanvas;
                  function w3RealComponent(ctx) { return KC.el("div", {}, "real"); }
                  KC.defineScene("s01", function (ctx) {
                    window.myRealComponentExtra = w3RealComponent(ctx);
                    return KC.el("div", {}, "scene");
                  });
                })();
                """,
                encoding="utf-8",
            )
            base_sb = {
                "meta": {
                    "aspect": "16:9", "width": 1920, "height": 1080, "duration": 6.0,
                    "require_new_components": True,
                },
                "scenes": [{"id": "s01", "renderer": "s01", "start": 0.0, "end": 6.0, "data": {}}],
            }
            sb_path = proj / "storyboard.json"
            sb_path.write_text(json.dumps(base_sb, ensure_ascii=False), encoding="utf-8")

            for bad in ("div", "span", "s01", "x", "myRealComponent"):
                sb_bad = json.loads(json.dumps(base_sb))
                sb_bad["meta"]["new_components"] = [{"name": "假组件", "symbol": bad}]
                g1 = run_gate1_static_code_audit(proj, sb_bad)
                by = {c["id"]: c for c in g1["checks"]}
                self.assertEqual(
                    by["gate1_new_component_increment"]["severity"], "fail",
                    f"symbol={bad!r} 不应通过新组件活水校验: {by['gate1_new_component_increment']}",
                )

            sb_ok = json.loads(json.dumps(base_sb))
            sb_ok["meta"]["new_components"] = [{"name": "真实新组件", "symbol": "w3RealComponent"}]
            g1_ok = run_gate1_static_code_audit(proj, sb_ok)
            by_ok = {c["id"]: c for c in g1_ok["checks"]}
            self.assertEqual(by_ok["gate1_new_component_increment"]["severity"], "pass")

            # blind_review 写入自动绑定 visual_hash
            written = write_blind_review(proj, _valid_blind_review())
            current_hash = qa.compute_visual_hash(proj, base_sb)
            self.assertEqual(written["visual_hash"], current_hash)
            review_file = proj / "output" / "blind_review.json"
            self.assertEqual(json.loads(review_file.read_text(encoding="utf-8"))["visual_hash"], current_hash)
            g4_fresh = evaluate_gate4_blind_review(proj, require_blind_review=True)
            self.assertEqual(g4_fresh["status"], "pass")
            self.assertFalse(g4_fresh.get("stale"))

            # 画面源码改动后 visual_hash 过期 -> stale 阻断并要求重新盲审
            (proj / "scenes.js").write_text("// changed visuals", encoding="utf-8")
            g4_stale = evaluate_gate4_blind_review(proj, require_blind_review=True)
            self.assertEqual(g4_stale["status"], "fail")
            self.assertTrue(g4_stale.get("stale"))
            stale_checks = {c["id"]: c for c in g4_stale["checks"]}
            self.assertEqual(stale_checks["gate4_blind_review_stale"]["severity"], "fail")
            self.assertIn("stale", stale_checks["gate4_blind_review_stale"]["detail"].lower())
            self.assertIn("重新盲审", stale_checks["gate4_blind_review_stale"]["detail"])

            # 向后兼容：旧 fixture 未写 visual_hash 仍可通过
            old_payload = _valid_blind_review()
            review_file.write_text(json.dumps(old_payload, ensure_ascii=False), encoding="utf-8")
            g4_legacy = evaluate_gate4_blind_review(proj, require_blind_review=True)
            self.assertEqual(g4_legacy["status"], "pass")
            self.assertFalse(g4_legacy.get("stale"))

    # ── 4. 9:16 / 3:4 字幕安全区 + 组件宽度自适应 + 相机 focus 原点 ──────
    def test_portrait_safe_areas_ui_widths_and_camera_focus_origin(self) -> None:
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory(prefix="koubo_w3_portrait_") as td:
            proj = Path(td) / "portrait_proj"
            proj.mkdir(parents=True)
            (proj / "scenes.js").write_text(
                r"""
                (function () {
                  const KC = window.KouboCanvas;
                  const el = KC.el;
                  KC.defineScene("w3_components", function (ctx) {
                    const card = ctx.uiCardPullout({
                      progress: 1,
                      polarity: "light",
                      background: "#E5E7EB",
                      pullout: el("div", { style: { fontSize: "48px", fontWeight: "900", color: "#111827", padding: "32px" } }, "剥离卡片"),
                      badge: "核心卡片",
                    });
                    const closeup = ctx.uiCleanCloseup({ title: "去噪特写", badge: "重点", progress: 1 },
                      el("div", { style: { fontSize: "40px", fontWeight: "800" } }, "只保留关键信息"),
                    );
                    const stage = ctx.realUIStage({ kind: "mac_light", title: "Demo.app", width: 1240 },
                      el("div", { style: { fontSize: "40px", fontWeight: "800", color: "#0F172A" } }, "真实软件窗口"),
                    );
                    return el("div", { style: { position: "absolute", inset: "0", background: "#F7FAF9" } },
                      el("div", { dataset: { w3: "card" }, style: { position: "absolute", left: "0", top: "0" } }, card),
                      el("div", { dataset: { w3: "closeup" }, style: { position: "absolute", left: "40px", top: "360px", width: "max-content" } }, closeup),
                      el("div", { dataset: { w3: "stage" }, style: { position: "absolute", left: "40px", top: "760px", width: "max-content" } }, stage),
                    );
                  });
                  KC.defineScene("w3_cam_focus", function (ctx) {
                    return el("div", { style: { position: "absolute", inset: "0", background: "#101827", color: "#FFF", fontSize: "64px" } }, "CAM");
                  });
                })();
                """,
                encoding="utf-8",
            )

            def _sb(meta: dict, scenes: list[dict]) -> dict:
                return {"meta": meta, "scenes": scenes}

            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-gpu-sandbox"])
                try:
                    page = browser.new_page(viewport={"width": 1920, "height": 1080})
                    page.goto(STAGE_HTML_PATH.resolve().as_uri(), wait_until="load")
                    page.add_script_tag(content=(proj / "scenes.js").read_text(encoding="utf-8"))

                    def _load(meta: dict) -> dict:
                        sb = _sb(meta, [
                            {"id": "s1", "renderer": "w3_components", "start": 0.0, "end": 3.0},
                        ])
                        page.evaluate("sb => window.loadStoryboard(sb)", sb)
                        page.evaluate("() => window.__kouboWaitReady()")
                        page.evaluate("t => window.renderAt(t)", 0.5)
                        return page.evaluate("""() => {
                            const KC = window.KouboCanvas;
                            const dom = window.__kouboInspectDom();
                            const w = (sel) => {
                                const n = document.querySelector(sel);
                                return n ? Math.round(n.getBoundingClientRect().width) : 0;
                            };
                            return {
                              safe: KC.getSafeArea(),
                              safeY: dom.subtitle_safe_y,
                              cardW: w('[data-w3="card"] .kb-ui-card-pullout .kb-surface'),
                              closeupW: w('[data-w3="closeup"] .kb-ui-clean-closeup'),
                              stageW: w('[data-w3="stage"] [data-koubo-subject="1"]'),
                            };
                        }""")

                    # 9:16 竖屏
                    r916 = _load({"aspect": "9:16", "width": 1080, "height": 1920, "no_presenter": True})
                    self.assertEqual(r916["safe"]["bottom"], 466)
                    self.assertEqual(r916["safeY"], 1454)
                    self.assertLessEqual(r916["cardW"], 972)
                    self.assertLessEqual(r916["closeupW"], 972)
                    self.assertLessEqual(r916["stageW"], 972)
                    self.assertEqual(r916["cardW"], 972)
                    self.assertEqual(r916["closeupW"], 972)
                    self.assertEqual(r916["stageW"], 972)

                    # 3:4 竖屏
                    r34 = _load({"aspect": "3:4", "width": 1080, "height": 1440, "no_presenter": True, "subtitle": {"style": "capsule_dark"}})
                    self.assertEqual(r34["safe"]["bottom"], 358)
                    self.assertEqual(r34["safeY"], 1082)
                    self.assertLessEqual(r34["cardW"], 972)

                    # 字幕关闭：保留底部 80px
                    rhide = _load({"aspect": "9:16", "width": 1080, "height": 1920, "no_presenter": True, "subtitle": {"hidden": True}})
                    self.assertEqual(rhide["safe"]["bottom"], 80)
                    self.assertEqual(rhide["safeY"], 1840)

                    # 自定义 bottom_margin 联动
                    rcustom = _load({"aspect": "9:16", "width": 1080, "height": 1920, "no_presenter": True, "subtitle": {"bottom_margin": 350}})
                    self.assertEqual(rcustom["safe"]["bottom"], 506)
                    self.assertEqual(rcustom["safeY"], 1414)

                    # 横屏默认兼容 1920 宽度
                    rland = _load({"aspect": "16:9", "width": 1920, "height": 1080, "no_presenter": True})
                    self.assertEqual(rland["safe"]["bottom"], 138)
                    self.assertEqual(rland["safeY"], 942)
                    self.assertEqual(rland["cardW"], 1200)
                    self.assertEqual(rland["closeupW"], 1260)
                    self.assertEqual(rland["stageW"], 1240)

                    # applyCameraMotion 真实使用 focus/target 作为 transformOrigin
                    sb_cam = _sb(
                        {"aspect": "16:9", "width": 1920, "height": 1080},
                        [{
                            "id": "s1", "renderer": "w3_cam_focus", "start": 0.0, "end": 3.0,
                            "camera_motion": {"kind": "push_in", "allow_legacy": True, "from": 1.0, "to": 1.2, "focus": [0.25, 0.75]},
                        }],
                    )
                    page.evaluate("sb => window.loadStoryboard(sb)", sb_cam)
                    page.evaluate("() => window.__kouboWaitReady()")
                    page.evaluate("t => window.renderAt(t)", 1.5)
                    origin = page.eval_on_selector(".koubo-scene-cam", "el => el.style.transformOrigin")
                    self.assertEqual(origin, "25% 75%")

                    sb_cam_pct = _sb(
                        {"aspect": "16:9", "width": 1920, "height": 1080},
                        [{
                            "id": "s1", "renderer": "w3_cam_focus", "start": 0.0, "end": 3.0,
                            "camera_motion": {"kind": "push_in", "allow_legacy": True, "from": 1.0, "to": 1.2, "target": ["80%", "20%"]},
                        }],
                    )
                    page.evaluate("sb => window.loadStoryboard(sb)", sb_cam_pct)
                    page.evaluate("() => window.__kouboWaitReady()")
                    page.evaluate("t => window.renderAt(t)", 1.5)
                    origin2 = page.eval_on_selector(".koubo-scene-cam", "el => el.style.transformOrigin")
                    self.assertEqual(origin2, "80% 20%")
                finally:
                    browser.close()

    def test_compose_subtitle_bottom_margins_for_9x16_and_3x4(self) -> None:
        r916 = compose._SubtitleRenderer(1080, 1920, style="capsule_dark")
        r34 = compose._SubtitleRenderer(1080, 1440, style="capsule_dark")
        rland = compose._SubtitleRenderer(1920, 1080, style="capsule_dark")
        self.assertEqual(r916._base_bottom_margin(42), 310)
        self.assertEqual(r34._base_bottom_margin(42), 210)
        self.assertEqual(rland._base_bottom_margin(42), 42)
        # 实际渲染 3:4 字幕：底部 210px 区保持干净，字幕落在中下部而不是冲到画面上半部
        canvas = np.full((1440, 1080, 3), 20, dtype=np.uint8)
        r34.render_overlay(canvas, "这是一条用来核验三比四竖屏字幕安全区的双行测试字幕文案")
        self.assertEqual(int(np.max(canvas[1440 - 200 :, :])), 20)
        ys = np.where(canvas.max(axis=2) > 80)[0]
        self.assertTrue(len(ys) > 0)
        self.assertGreaterEqual(int(ys.min()), 820)

    # ── 5. Gate 3 竖屏光流采样保持真实纵横比 ─────────────────────────────
    def test_gate3_forensics_sampling_keeps_portrait_aspect(self) -> None:
        self.assertEqual(_fit_forensics_frame_size(1920, 1080), (320, 180))
        self.assertEqual(_fit_forensics_frame_size(1080, 1920), (180, 320))
        self.assertEqual(_fit_forensics_frame_size(1080, 1440), (240, 320))

        with tempfile.TemporaryDirectory(prefix="koubo_w3_sampling_") as td:
            v916 = _make_video(Path(td) / "v916.mp4", dur=1.0, w=360, h=640)
            v34 = _make_video(Path(td) / "v34.mp4", dur=1.0, w=480, h=640)
            times, frames = _sample_video_frames_for_forensics(v916, sample_fps=4.0)
            self.assertGreaterEqual(len(frames), 2)
            self.assertEqual(frames[0].shape[:2], (320, 180))
            self.assertGreater(times[-1], times[0])
            _t2, frames2 = _sample_video_frames_for_forensics(v34, sample_fps=4.0)
            self.assertEqual(frames2[0].shape[:2], (320, 240))
            self.assertGreater(frames2[0].shape[0], frames2[0].shape[1], "3:4 采样后仍应为竖图")

        self.assertEqual(resolve_canvas_size({"aspect": "3:4"}), (1080, 1440, True))
        self.assertEqual(resolve_canvas_size({"aspect": "9:16"}), (1080, 1920, True))

    # ── 6. stock.py 竖屏放行竖拍实拍 + matcher 透传 ─────────────────────
    def test_stock_portrait_orientation_and_matcher_passthrough(self) -> None:
        # 横屏拒绝竖拍；竖屏放行短边 >=720 的竖拍，仍接受高分横屏
        ok_ls, _ = stock.classify_stock_resolution(1080, 1920, is_video=True)
        self.assertFalse(ok_ls)
        ok_p, framed_p = stock.classify_stock_resolution(1080, 1920, orientation="portrait", is_video=True)
        self.assertTrue(ok_p)
        self.assertFalse(framed_p)
        ok_p720, framed_p720 = stock.classify_stock_resolution(720, 1280, orientation="portrait", is_video=True)
        self.assertTrue(ok_p720)
        self.assertTrue(framed_p720)
        ok_small, _ = stock.classify_stock_resolution(360, 640, orientation="portrait", is_video=True)
        self.assertFalse(ok_small)
        ok_ls_hd, _ = stock.classify_stock_resolution(1920, 1080, orientation="portrait", is_video=True)
        self.assertTrue(ok_ls_hd)

        # Pexels 候选选择：竖屏优先竖拍；横屏项目不选竖拍
        files = [
            {"link": "https://x/land1080.mp4", "width": 1920, "height": 1080},
            {"link": "https://x/port1080.mp4", "width": 1080, "height": 1920},
        ]
        link_p, w_p, h_p = stock._pexels_pick_video(files, orientation="portrait")
        self.assertEqual(link_p, "https://x/port1080.mp4")
        self.assertGreater(h_p, w_p)
        link_l, w_l, h_l = stock._pexels_pick_video(files, orientation="landscape")
        self.assertEqual(link_l, "https://x/land1080.mp4")
        self.assertGreater(w_l, h_l)

        # matcher 将项目 is_portrait 透传给 stock.fetch_stock_assets
        with tempfile.TemporaryDirectory(prefix="koubo_w3_matcher_") as td:
            proj = Path(td) / "match_proj"
            proj.mkdir(parents=True)
            (proj / "storyboard.json").write_text(
                json.dumps({"meta": {"aspect": "9:16", "width": 1080, "height": 1920}}, ensure_ascii=False),
                encoding="utf-8",
            )
            (proj / "subtitles.json").write_text(
                json.dumps([{"start": 0.0, "end": 3.0, "text": "竖屏口播匹配测试素材"}], ensure_ascii=False),
                encoding="utf-8",
            )
            captured: list[dict] = []

            def _fake_fetch(*args, **kwargs):
                captured.append(dict(kwargs))
                return {"candidates": []}

            with mock.patch.object(matcher, "_discover_own_assets", return_value=[]), \
                 mock.patch.object(matcher, "seed_local_library_from_workspace", return_value={"videos": 0, "images": 0}), \
                 mock.patch.object(matcher, "list_local_library_assets", return_value=[]), \
                 mock.patch.object(matcher, "fetch_stock_assets", side_effect=_fake_fetch):
                matcher.match_project_assets(
                    proj, pacing="curated", per_query_count=1, max_video_themes=1, max_image_themes=0,
                    with_receipts=False, max_receipts=0, auto_promote=False, own_first=False, external_stock=True,
                )
            self.assertTrue(captured)
            for kw in captured:
                self.assertIs(kw.get("is_portrait"), True)
                self.assertEqual(kw.get("orientation"), "portrait")

    # ── 7. graphics.py 提清 + camera.py 1.6× 默认上限 ────────────────────
    def test_graphics_stage_video_max_width_and_camera_zoom_cap(self) -> None:
        with tempfile.TemporaryDirectory(prefix="koubo_w3_graphics_") as td:
            proj = Path(td) / "gfx_proj"
            proj.mkdir(parents=True)
            vid = _make_video(proj / "assets" / "own" / "rec.mp4", dur=1.0, w=640, h=360)
            sb = {
                "meta": {"aspect": "16:9", "width": 1920, "height": 1080, "fps": 10},
                "scenes": [{"id": "s1", "start": 0.0, "end": 1.0, "data": {"video": "assets/own/rec.mp4"}}],
            }
            seen_maxw: list[int] = []

            def _fake_extract(path, fps=10, max_w=960, **kwargs):
                seen_maxw.append(int(max_w))
                return {"dir": proj, "pattern": "frame_%05d.jpg", "fps": int(fps), "count": 1, "w": int(max_w), "h": 360}

            with mock.patch.object(graphics, "extract_video_frames", side_effect=_fake_extract):
                graphics.prepare_storyboard_payload(sb, base_dir=proj, extract_stage_videos=True)
            self.assertEqual(seen_maxw[-1], 1920, "1080p 舞台内嵌视频保 1920 高清源")

            sb_portrait = {
                "meta": {"aspect": "9:16", "width": 1080, "height": 1920, "fps": 10},
                "scenes": [{"id": "s1", "start": 0.0, "end": 1.0, "data": {"video": "assets/own/rec.mp4"}}],
            }
            with mock.patch.object(graphics, "extract_video_frames", side_effect=_fake_extract):
                graphics.prepare_storyboard_payload(sb_portrait, base_dir=proj, extract_stage_videos=True)
            self.assertEqual(seen_maxw[-1], 1280)

            sb_override = {
                "meta": {"aspect": "9:16", "width": 1080, "height": 1920, "fps": 10, "stage_video_max_w": 1600},
                "scenes": [{"id": "s1", "start": 0.0, "end": 1.0, "data": {"video": "assets/own/rec.mp4"}}],
            }
            with mock.patch.object(graphics, "extract_video_frames", side_effect=_fake_extract):
                graphics.prepare_storyboard_payload(sb_override, base_dir=proj, extract_stage_videos=True)
            self.assertEqual(seen_maxw[-1], 1600)
            self.assertTrue(vid.is_file())

        # camera.py 默认最大 1.6×，仅 allow_extreme_zoom=True 放行到硬顶 3.6×
        self.assertEqual(camera._DEFAULT_MAX_ZOOM, 1.6)
        self.assertEqual(camera._HARD_MAX_ZOOM, 3.6)
        sb_cam = {
            "camera_track": [
                {"at": 1.0, "zoom": 2.5, "target": [0.4, 0.4]},
                {"at": 2.0, "zoom": 3.0, "target": [0.6, 0.6], "allow_extreme_zoom": True},
                {"at": 3.0, "zoom": 4.2, "target": [0.5, 0.5], "allow_extreme_zoom": True},
            ]
        }
        cues = camera.normalize_camera_track(sb_cam)
        self.assertEqual(len(cues), 3)
        self.assertAlmostEqual(cues[0]["zoom"], 1.6, places=3)
        self.assertFalse(cues[0]["allow_extreme_zoom"])
        self.assertAlmostEqual(cues[1]["zoom"], 3.0, places=3)
        self.assertTrue(cues[1]["allow_extreme_zoom"])
        self.assertAlmostEqual(cues[2]["zoom"], 3.6, places=3)

    # ── 8. compose.py over_person 渲染 over_stage 媒体 ───────────────────
    def test_compose_over_person_renders_over_stage_media(self) -> None:
        with tempfile.TemporaryDirectory(prefix="koubo_w3_overperson_") as td:
            proj = Path(td) / "op_proj"
            proj.mkdir(parents=True)
            cw, ch = 640, 360
            img_path = proj / "assets" / "broll" / "blue_stage.jpg"
            img_path.parent.mkdir(parents=True)
            Image.new("RGB", (640, 360), (20, 40, 220)).save(img_path, quality=92)
            sb = {
                "meta": {"width": cw, "height": ch, "fps": 30, "no_presenter": True},
                "person": [{"t": 0.0, "mode": "hidden"}],
                "media_clips": [{
                    "id": "m1", "src": "assets/broll/blue_stage.jpg", "start": 0.0, "end": 4.0,
                    "layout": "framed_center", "frame": "none", "area": 0.45, "anchor": [0.5, 0.5],
                    "fade_in": 0.0, "fade_out": 0.0, "ken_burns": False,
                }],
            }
            track = media.MediaClipTrack(proj, sb, duration=4.0, canvas_w=cw, canvas_h=ch, prepare_videos=False)
            try:
                bx0, by0, bx1, by1 = track.clips[0]["box_xyxy"]
                cx, cy = (bx0 + bx1) // 2, (by0 + by1) // 2
                gfx = np.zeros((ch, cw, 4), dtype=np.uint8)  # 全透明前景层
                src_frame = np.zeros((ch, cw, 3), dtype=np.uint8)
                tl = compose._build_person_timeline(sb, cw, ch, cw, ch)
                st = compose._eval_person_state(tl, 1.5)
                sub_r = compose._SubtitleRenderer(cw, ch, hidden=True)
                final, _ = compose._compose_frame(
                    gfx, src_frame, st, compose._MaskCache(), sub_r, None,
                    {"cx": 0.5, "cy": 0.4, "size": 0.5}, topbar_h=0, media_track=track,
                    t=1.5, sequential=False, is_over_person=True,
                )
                px = final[cy, cx]
                self.assertGreater(int(px[0]), 180, f"over_person 分支应渲染 over_stage 蓝色媒体，实测 BGR={px}")
                self.assertLess(int(px[2]), 60)
            finally:
                track.close()

    # ── 9. stage_fg `.koubo-fg` CSS 隔离 ─────────────────────────────────
    def test_stage_fg_css_isolation_only_exposes_koubo_fg(self) -> None:
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory(prefix="koubo_w3_stagefg_") as td:
            proj = Path(td) / "fg_proj"
            proj.mkdir(parents=True)
            (proj / "scenes.js").write_text(
                r"""
                (function () {
                  const KC = window.KouboCanvas;
                  const el = KC.el;
                  KC.defineScene("fg_iso", function (ctx) {
                    return el("div", { className: "fg-bg", style: { position: "absolute", inset: "0", background: "#F5F2EB" } },
                      el("div", {
                        className: "koubo-fg fg-badge",
                        style: { position: "absolute", left: "80px", top: "60px", width: "240px", height: "96px", background: "#FF3B30", color: "#FFF", fontSize: "28px", fontWeight: "800" },
                      }, el("span", { className: "fg-child" }, "前景胶囊"))
                    );
                  });
                })();
                """,
                encoding="utf-8",
            )
            sb = {
                "meta": {"width": 640, "height": 360, "fps": 15, "no_presenter": True},
                "scenes": [{
                    "id": "s1", "renderer": "fg_iso", "start": 0.0, "end": 1.0,
                    "layer": "media_sandwich",
                }],
            }
            (proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")

            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-gpu-sandbox"])
                try:
                    page = browser.new_page(viewport={"width": 640, "height": 360})
                    page.goto(STAGE_HTML_PATH.resolve().as_uri(), wait_until="load")
                    page.add_script_tag(content=(proj / "scenes.js").read_text(encoding="utf-8"))
                    page.evaluate("sb => window.loadStoryboard(sb)", sb)
                    page.evaluate("() => window.__kouboWaitReady()")
                    page.evaluate("() => { window.KouboCanvas.setDepthPass('stage_fg'); window.renderAt(0.5); }")
                    info = page.evaluate("""() => {
                        const hasClass = document.documentElement.classList.contains('koubo-pass-stage-fg');
                        const bg = document.querySelector('.fg-bg');
                        const fg = document.querySelector('.fg-badge');
                        const child = document.querySelector('.fg-child');
                        return {
                          hasClass,
                          bgVis: bg ? getComputedStyle(bg).visibility : null,
                          fgVis: fg ? getComputedStyle(fg).visibility : null,
                          childVis: child ? getComputedStyle(child).visibility : null,
                        };
                    }""")
                    self.assertTrue(info["hasClass"])
                    self.assertEqual(info["bgVis"], "hidden")
                    self.assertEqual(info["fgVis"], "visible")
                    self.assertEqual(info["childVis"], "visible")
                finally:
                    browser.close()

            # 端到端透明前景帧：普通背景层必须彻底透明，只输出 .koubo-fg 像素
            fg_map = graphics.render_stage_fg_frames(sb, [0.5], [(0.0, 1.0)], base_dir=proj)
            self.assertIn(0.5, fg_map)
            bgra = fg_map[0.5]
            self.assertEqual(bgra.shape[2], 4)
            # 右下角背景区域绝对不能出现不透明底色（否则会盖死夹在中间的实拍媒体）
            self.assertEqual(int(bgra[330, 610, 3]), 0)
            self.assertGreater(int(bgra[100, 120, 3]), 200)


if __name__ == "__main__":
    unittest.main()
