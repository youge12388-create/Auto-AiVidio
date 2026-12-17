"""防劣质视频四道铁闸 + 十大对标级注意力组件 + 引擎去毒自动化测试。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from koubo.acceptance_gate import (
    evaluate_gate4_blind_review,
    run_acceptance_gate,
    run_gate1_static_code_audit,
)
from koubo.config import STAGE_HTML_PATH, resolve_subtitle_font_path
from koubo.media import normalize_media_clips


def _write_dummy_img(path: Path) -> Path:
    import cv2
    import numpy as np

    path.parent.mkdir(parents=True, exist_ok=True)
    img = np.full((720, 1280, 3), (45, 55, 70), dtype=np.uint8)
    cv2.rectangle(img, (180, 120), (1100, 600), (210, 220, 235), -1)
    cv2.imwrite(str(path), img)
    return path


class TestEngineDetoxAndStudioComponents(unittest.TestCase):
    def test_auto_camera_motion_defaults_to_false(self) -> None:
        """去毒验收：未显式请求 auto_camera_motion 时，画框媒体默认 100% 稳态，不再偷偷交替缩放。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            img1 = _write_dummy_img(root / "assets" / "own" / "a.jpg")
            sb = {
                "meta": {"aspect": "16:9", "width": 1920, "height": 1080, "no_presenter": True},
                "media_clips": [
                    {"id": "c1", "src": str(img1), "media_type": "image", "source": "own", "layout": "framed_center", "area": 0.32, "start": 0.0, "end": 4.0},
                ],
                "scenes": [],
            }
            norm = normalize_media_clips(root, sb, duration=4.0, canvas_w=1920, canvas_h=1080)
            self.assertEqual(len(norm[0]["keys"]), 1)

    def test_studio_fonts_installed_and_resolved(self) -> None:
        """字体升级验收：默认字幕字体不再回退微软雅黑，解析至仓内精工字体。"""
        fp_dark = resolve_subtitle_font_path("capsule_dark")
        fp_cin = resolve_subtitle_font_path("cinema")
        self.assertTrue(Path(fp_dark).is_file())
        self.assertTrue(Path(fp_cin).is_file())
        self.assertNotIn("msyh", fp_dark.lower())
        self.assertIn("misans", fp_dark.lower())
        self.assertIn("smileysans", fp_cin.lower())

    def test_all_10_studio_components_render_with_zero_errors_and_real_fonts(self) -> None:
        """十大对标级组件 + 四曲线 + 无目标缩放中和在真实 Chrome 舞台全量验证。"""
        from playwright.sync_api import sync_playwright

        errors: list[str] = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-gpu-sandbox"])
            try:
                page = browser.new_page(viewport={"width": 1920, "height": 1080})
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.goto(STAGE_HTML_PATH.resolve().as_uri(), wait_until="load")
                page.add_script_tag(
                    content=r"""
                    const KC = window.KouboCanvas;
                    KC.defineScene("studio_all", function (ctx) {
                      const lt = ctx.localT;
                      const cam = ctx.directedCamera([
                        { t: 0, zoom: 1, x: 0, y: 0 },
                        { t: 0.5, moveDur: 0.5, focusX: 0.5, focusY: 0.45, zoom: 1.25 },
                      ]);
                      const ui = ctx.realUIStage(
                        { kind: "mac_light", width: 960, title: "Demo", cursor: { x: 420, y: 200, opacity: 1, pressed: lt > 1.2 } },
                        ctx.el("h1", { style: { fontSize: "84px", fontWeight: "900", color: "#0F172A", margin: "0" } }, "一句话讲清核心")
                      );
                      const body = ctx.el("div", { style: { position: "absolute", inset: "0", background: "#FFFFFF", display: "flex", alignItems: "center", justifyContent: "center" } },
                        ctx.materialVerdict({ material: ui, verdict: ctx.strikeFlip({ label: "旧方案", progress: KC.settle(lt, 0.2, 0.35) }), progress: KC.glide(lt, 1.5, 0.4) }),
                        ctx.spotlight({ rects: [{ x: 480, y: 260, w: 960, h: 480, r: 24 }], progress: KC.glide(lt, 0.3, 0.3) }),
                        ctx.persistentLoopBar([{ num: "01", label: "痛点" }, { num: "02", label: "解法" }], 1, { variant: "top_rail" }),
                      );
                      return ctx.handoff(ctx.cameraFrame(cam, body), { enter: "settle", exit: "fade" });
                    });
                    KC.defineScene("montage_and_3d", function (ctx) {
                      const tiles = [
                        { render: () => ctx.el("div", { style: { width: "100%", height: "100%", background: "#141519" } }) },
                        { render: () => ctx.el("div", { style: { width: "100%", height: "100%", background: "#8554E8" } }) },
                        { render: () => ctx.el("div", { style: { width: "100%", height: "100%", background: "#10B981" } }) },
                        { render: () => ctx.el("div", { style: { width: "100%", height: "100%", background: "#F5C451" } }) },
                      ];
                      return ctx.el("div", { style: { position: "absolute", inset: "0", display: "grid", gridTemplateColumns: "1fr 1fr", gap: "16px", padding: "40px", background: "#0F1117" } }, ...tiles.map((t) => t.render()));
                    });
                    """
                )
                sb = {
                    "meta": {"aspect": "16:9", "width": 1920, "height": 1080},
                    "scenes": [
                        {"id": "s1", "renderer": "studio_all", "start": 0.0, "end": 3.0, "camera_motion": "dolly_drift"},
                        {"id": "s2", "renderer": "montage_and_3d", "start": 3.0, "end": 6.0, "camera_motion": "none"},
                    ],
                }
                page.evaluate("sb => window.loadStoryboard(sb)", sb)
                page.evaluate("() => window.__kouboWaitReady()")
                page.evaluate("t => window.renderAt(t)", 1.0)
                # 确认 dolly_drift 已被舞台中和（无 .koubo-scene-cam 外层包裹）
                cam_wrap = page.query_selector(".koubo-scene-cam")
                self.assertIsNone(cam_wrap)
                dom_info = page.evaluate("() => window.__kouboInspectDom()")
                self.assertTrue(dom_info["ok"])
                self.assertFalse(dom_info["yahei_fallback"])
                self.assertTrue(any("KouboSans" in f for f in dom_info["loaded_fonts"]))
                page.evaluate("t => window.renderAt(t)", 4.8)
            finally:
                browser.close()
        self.assertEqual(errors, [])


class TestFourGateAntiSlopAcceptance(unittest.TestCase):
    def test_poisoned_slop_video_is_100_percent_blocked_by_all_4_gates(self) -> None:
        """反面验毒测试：同时塞入瞎放大、Math.sin 飘忽、叠字、PPT 页眉、小作文、死静止与自评 5 分，四道铁闸必须全部精准拦截！"""
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "poison_slop"
            proj.mkdir(parents=True)
            sb = {
                "meta": {"aspect": "16:9", "width": 1920, "height": 1080, "duration": 9.0, "auto_camera_motion": True},
                "scenes": [
                    {"id": "s1_zoom_overlap", "renderer": "s1_zoom_overlap", "start": 0.0, "end": 3.0, "camera_motion": "dolly_drift"},
                    {"id": "s2_wobble_ppt", "renderer": "s2_wobble_ppt", "start": 3.0, "end": 6.0, "camera_motion": "none"},
                    {"id": "s3_dead_ppt", "renderer": "s3_dead_ppt", "start": 6.0, "end": 9.0, "camera_motion": "none"},
                ],
            }
            (proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False, indent=2), encoding="utf-8")
            (proj / "scenes.js").write_text(
                r"""
                (function(){
                  const KC = window.KouboCanvas;
                  const el = KC.el;
                  // S1: 故意在场景内做无观察目标的整屏慢放大 + 叠字残影 + 微软雅黑
                  KC.defineScene("s1_zoom_overlap", function(ctx) {
                    const sc = 1.0 + ctx.localT * 0.045;
                    return el("div", {
                      style: {
                        position: "absolute", inset: "0", background: "#0B0E17",
                        fontFamily: "'Microsoft YaHei', sans-serif",
                        transform: `scale(${sc.toFixed(4)})`, transformOrigin: "50% 50%",
                      }
                    },
                      el("div", { style: { position: "absolute", left: "120px", top: "24px", fontSize: "18px", color: "#94A3B8" } }, "PART 01 / OVERVIEW"),
                      el("div", { style: { position: "absolute", left: "300px", top: "400px", width: "900px", fontSize: "84px", color: "#fff" } }, "旧标题没有退场干净"),
                      el("div", { style: { position: "absolute", left: "310px", top: "408px", width: "900px", fontSize: "84px", color: "#F5C451" } }, "新标题直接叠在上面"),
                      el("div", { style: { position: "absolute", left: "120px", top: "700px", width: "1600px", fontSize: "18px", color: "#cbd5e1" } },
                        "这是一段非常冗长的十八像素暗黑网页表单小作文用来测试铁闸二是否能准确抓住满屏密麻小字并彻底阻断这种廉价低质网页感画面输出给观众看")
                    );
                  });
                  // S2: 故意用 Math.sin 做飘忽往复晃动 + PPT 顶部页眉
                  KC.defineScene("s2_wobble_ppt", function(ctx) {
                    const bobY = Math.sin(ctx.localT * 5.2) * 34;
                    const bobX = Math.cos(ctx.localT * 4.4) * 28;
                    return el("div", { style: { position: "absolute", inset: "0", background: "#111827" } },
                      el("div", { style: { position: "absolute", left: "80px", top: "22px", fontSize: "18px", color: "#94A3B8" } }, "STEP 02 / DETAILS"),
                      el("div", {
                        style: {
                          position: "absolute", left: "360px", top: "260px", width: "1200px", height: "460px",
                          background: "#1E293B", borderRadius: "20px", padding: "48px", color: "#fff",
                          transform: `translate3d(${bobX.toFixed(1)}px, ${bobY.toFixed(1)}px, 0)`,
                        }
                      },
                        el("div", { style: { fontSize: "72px", fontWeight: "800" } }, "飘忽不定的晃动卡片"),
                        el("div", { style: { fontSize: "42px", marginTop: "24px", color: "#38BDF8" } }, "全程都在正弦波乱晃没有停稳")
                      )
                    );
                  });
                  // S3: 完全死静止的 PPT 幕
                  KC.defineScene("s3_dead_ppt", function(ctx) {
                    return el("div", { style: { position: "absolute", inset: "0", background: "#FFFFFF", display: "flex", alignItems: "center", justifyContent: "center" } },
                      el("div", { style: { fontSize: "72px", fontWeight: "800", color: "#19191C" } }, "一动不动的死PPT")
                    );
                  });
                })();
                """,
                encoding="utf-8",
            )
            # 故意写一份“作者自夸 5 分”的假盲审文件，测试铁闸 4 能否戳穿并拒放！
            out_dir = proj / "output"
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "blind_review.json").write_text(
                json.dumps({
                    "reviewer_role": "self",
                    "dimensions": {
                        "restraint_no_slop": {"score": 5, "evidence": "我自己觉得非常不错很有高级感"},
                        "focus_and_hierarchy": {"score": 5, "evidence": "我自己觉得字号很大很清晰"},
                        "causal_word_sync": {"score": 5, "evidence": "我自己觉得节奏非常好"},
                        "craft_and_aesthetics": {"score": 5, "evidence": "我自己觉得审美拉满"},
                        "hook_and_pacing": {"score": 5, "evidence": "我自己觉得开头非常抓人"},
                        "cleanliness_readability": {"score": 5, "evidence": "我自己觉得画面很干净"},
                    },
                }, ensure_ascii=False),
                encoding="utf-8",
            )

            rep = run_acceptance_gate(proj, require_blind_review=True, sample_fps=4.0, write=True)
            self.assertEqual(rep["status"], "fail")
            # 4 道铁闸每一道都必须准确 FAIL！
            self.assertEqual(rep["gates"]["gate1"]["status"], "fail")
            self.assertEqual(rep["gates"]["gate2"]["status"], "fail")
            self.assertEqual(rep["gates"]["gate3"]["status"], "fail")
            self.assertEqual(rep["gates"]["gate4"]["status"], "fail")

            failed_ids = {
                c["id"]
                for g in rep["gates"].values()
                for c in g["checks"]
                if c["severity"] == "fail"
            }
            self.assertIn("gate1_banned_camera_motion", failed_ids)
            self.assertIn("gate1_auto_zoom_enabled", failed_ids)
            self.assertIn("gate1_sinusoidal_float", failed_ids)
            self.assertIn("gate1_yahei_primary_font", failed_ids)
            self.assertIn("gate2_text_overlap", failed_ids)
            self.assertIn("gate2_ppt_chrome", failed_ids)
            self.assertIn("gate2_micro_text_wall", failed_ids)
            self.assertIn("gate3_aimless_global_zoom", failed_ids)
            self.assertIn("gate3_floating_wobble", failed_ids)
            self.assertIn("gate3_dead_ppt", failed_ids)
            self.assertIn("gate4_independent_reviewer", failed_ids)
            self.assertTrue((out_dir / "motion_profile.png").is_file())
            self.assertTrue((out_dir / "acceptance_report.md").is_file())

    def test_clean_studio_video_passes_all_4_gates(self) -> None:
        """正面验收：使用十大组件、干脆落定 + 停稳阅读窗 + 独立盲审的干净样本必须 4 道铁闸全绿通过。"""
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "clean_studio"
            proj.mkdir(parents=True)
            sb = {
                "payoff_manifest": [
                    {"t": 1.6, "expected_tokens": ["稳如磐石的实体界面"]},
                    {"t": 4.3, "expected_tokens": ["一眼锁死观众注意力"]},
                ],
                "meta": {"aspect": "16:9", "width": 1920, "height": 1080, "duration": 6.0},
                "scenes": [
                    {"id": "s1", "renderer": "s1", "start": 0.0, "end": 3.0, "camera_motion": "none"},
                    {"id": "s2", "renderer": "s2", "start": 3.0, "end": 6.0, "camera_motion": "none"},
                ],
            }
            (proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False, indent=2), encoding="utf-8")
            (proj / "scenes.js").write_text(
                r"""
                (function(){
                  const KC = window.KouboCanvas;
                  const el = KC.el;
                  KC.defineScene("s1", function(ctx) {
                    const lt = ctx.localT;
                    const p1 = KC.settle(lt, 0.05, 0.36);
                    const p2 = KC.settle(lt, 0.90, 0.38);
                    return el("div", { style: { position: "absolute", inset: "0", background: "#FFFFFF", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: "36px" } },
                      ctx.persistentLoopBar([{ num: "01", label: "核心对比" }, { num: "02", label: "结论" }], 0, { variant: "top_rail" }),
                      el("h1", { style: { fontSize: "96px", fontWeight: "900", color: "#0F172A", margin: "0", opacity: p1.toFixed(3), transform: `translate3d(0, ${(1 - p1) * 24}px, 0)` } }, "稳如磐石的实体界面"),
                      p2 > 0.01 ? el("div", {
                        className: "kb-pill",
                        style: { padding: "22px 54px", fontSize: "48px", opacity: p2.toFixed(3), transform: `translate3d(0, ${(1 - p2) * 20}px, 0)` }
                      }, "动作干脆 · 落定即稳") : null
                    );
                  });
                  KC.defineScene("s2", function(ctx) {
                    const lt = ctx.localT;
                    const pStrike = KC.settle(lt, 0.45, 0.35);
                    return el("div", { style: { position: "absolute", inset: "0", background: "#141519", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: "44px" } },
                      ctx.strikeFlip({
                        progress: pStrike,
                        target: el("div", { style: { fontSize: "64px", fontWeight: "800", color: "#FFFFFF", padding: "18px 40px" } }, "告别瞎放大与飘忽特效"),
                      }),
                      pStrike > 0.85 ? el("h2", { style: { fontSize: "76px", fontWeight: "900", color: "#D6BEFF", margin: "0" } }, "一眼锁死观众注意力") : null
                    );
                  });
                })();
                """,
                encoding="utf-8",
            )
            out_dir = proj / "output"
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "blind_review.json").write_text(
                json.dumps({
                    "reviewer_role": "independent_critic",
                    "dimensions": {
                        "restraint_no_slop": {"score": 5, "evidence": "S1 与 S2 落定后均有超过 1 秒稳态阅读窗，0 瞎放大与正弦飘动"},
                        "focus_and_hierarchy": {"score": 5, "evidence": "单屏字阶超 120px，黑白极性硬切，无任何 PPT 装饰页眉"},
                        "causal_word_sync": {"score": 4, "evidence": "红线划穿后立刻出结论，因果清晰"},
                        "craft_and_aesthetics": {"score": 5, "evidence": "MiSans Heavy + 无描边黑胶囊投影扎实，对齐 FredTalk 工艺"},
                        "hook_and_pacing": {"score": 5, "evidence": "首秒大字与胶囊两拍到位，3 秒切暗场破立，节奏干脆"},
                        "cleanliness_readability": {"score": 5, "evidence": "DOM 零叠字、零裁切，留白充裕"},
                    },
                    "summary": "干净稳重，达到对标基准",
                }, ensure_ascii=False),
                encoding="utf-8",
            )

            rep = run_acceptance_gate(proj, require_blind_review=True, sample_fps=4.0, write=True)
            self.assertEqual(rep["status"], "pass", msg=f"Unexpected failures: {rep['blocking_reasons']}")
            self.assertEqual(rep["gates"]["gate1"]["status"], "pass")
            self.assertEqual(rep["gates"]["gate2"]["status"], "pass")
            self.assertEqual(rep["gates"]["gate3"]["status"], "pass")
            self.assertEqual(rep["gates"]["gate4"]["status"], "pass")


if __name__ == "__main__":
    unittest.main()
