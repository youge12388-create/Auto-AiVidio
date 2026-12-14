"""最高原则“强抓注意力 × 最低完播门槛（替观众省力气）”硬约束与防矫枉过正冷却机制专项测试。

覆盖五大核心验真维度：
1. 实拍空镜三道硬红线（占比 + 段数 + 最大空窗期）与防 pure_motion/cinema_3d 静默绕过；
2. 宽屏界面截图缩小未聚焦（WorkBuddy v2 典型痛点）被铁闸 2 精准拦截；
3. 连续重复使用鼠标跟焦推近（防矫枉过正）被铁闸 1 冷却锁与画面稿校验精准拦截；
4. 四招界面聚焦工具箱（cursorFocusZoom / uiCardPullout / uiCleanCloseup / uiSpotlightCrop）轮换在真实 Chrome 中四道铁闸全绿通过，且产出 360px 手机缩略图；
5. Vibe 纯 3D 管线对配音解说长片未获显式实拍豁免时硬阻断。
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from koubo import qa, visual_script  # noqa: E402
from koubo.acceptance_gate import run_acceptance_gate, run_gate1_static_code_audit  # noqa: E402
from koubo.config import resolve_ffmpeg_binaries  # noqa: E402


def _make_dummy_video(path: Path, dur: float = 6.0, w: int = 1280, h: int = 720, seed_freq: int = 2) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    cmd = [
        ffmpeg_bin,
        "-y",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=size={w}x{h}:rate=30:duration={dur}",
        "-vf",
        f"hue=h={seed_freq * 45}",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
        "-an",
        str(path),
    ]
    subprocess.run(cmd, check=True)
    return path


def _make_wide_ui_screenshot(path: Path, w: int = 2560, h: int = 1440) -> Path:
    """生成高保真模拟宽屏软件界面截图（带清晰网格、选项行与真实像素纹理，供 Chrome DOM 体检）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    img = np.full((h, w, 3), (247, 250, 249), dtype=np.uint8)
    # 模拟侧边栏与主界面框
    cv2.rectangle(img, (0, 0), (420, h), (235, 240, 238), -1)
    cv2.rectangle(img, (460, 80), (w - 80, h - 80), (255, 255, 255), -1)
    cv2.rectangle(img, (460, 80), (w - 80, h - 80), (210, 220, 218), 3)
    # 模拟顶部导航栏与右侧下拉菜单区域
    for idx, label in enumerate(("Fast 0.21x", "Balanced 0.65x", "Ultra 1.20x", "GLM-5.2 1.58x")):
        y0 = 240 + idx * 140
        cv2.rectangle(img, (1520, y0), (2360, y0 + 100), (242, 248, 246), -1)
        cv2.rectangle(img, (1520, y0), (2360, y0 + 100), (0, 181, 120) if idx == 0 else (200, 210, 215), 4)
        cv2.putText(img, label, (1560, y0 + 66), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (17, 24, 39), 3, cv2.LINE_AA)
    cv2.imwrite(str(path), img)
    return path


def _write_blind_review(proj: Path) -> None:
    out_dir = proj / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "blind_review.json").write_text(
        json.dumps(
            {
                "reviewer_role": "independent_critic",
                "dimensions": {
                    "restraint_no_slop": {"score": 5, "evidence": "四招聚焦切换克制，每次推近后稳停超 1 秒，0 晃动"},
                    "focus_and_hierarchy": {"score": 5, "evidence": "横屏界面均经聚焦放大或剥离浮出，手机缩略图清晰可读"},
                    "causal_word_sync": {"score": 5, "evidence": "光标、剥离与聚光均卡准人声动作点触发"},
                    "craft_and_aesthetics": {"score": 5, "evidence": "实体柔和投影与高对比排版干净高级，无塑料感"},
                    "hook_and_pacing": {"score": 5, "evidence": "开场首秒即有明确鼠标跟焦动作，全程省力易看"},
                    "cleanliness_readability": {"score": 5, "evidence": "零叠字零裁切，留白充裕，无 PPT 装饰页眉"},
                },
                "summary": "四招轮换清晰省力，全部铁闸达标",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


class TestAttentionAndBrollHardening(unittest.TestCase):
    def test_broll_hard_redlines_block_low_ratio_few_segments_and_long_drought(self) -> None:
        """硬要求一验收：拦截实拍占比不足、段数不足、超过 22s 实拍空窗期；均衡排布则全绿通过。"""
        with tempfile.TemporaryDirectory(prefix="koubo_broll_hard_") as td:
            proj = Path(td) / "proj"
            proj.mkdir(parents=True)
            (proj / "scenes.js").write_text("// scenes", encoding="utf-8")
            (proj / "subtitles.json").write_text("[]", encoding="utf-8")

            # 生成 4 份不同的真实视频空镜（带独立色相保证 SHA-256 唯一）
            vids = [
                _make_dummy_video(proj / "assets" / "own" / f"real_{i}.mp4", dur=6.0, seed_freq=i + 1)
                for i in range(4)
            ]

            base_scenes = [
                {"id": f"s{i + 1:02d}", "renderer": f"s{i + 1:02d}", "start": i * 6.8, "end": min(68.0, (i + 1) * 6.8), "data": {}}
                for i in range(10)
            ]

            # 情况 1：只在前 20s 堆 1 段长空镜（总占比 29% 看似达标，但段数=1 < 4 且后 48s 全无实拍空窗！）
            sb_clustered = {
                "meta": {"width": 1920, "height": 1080, "duration": 68.0, "no_presenter": True},
                "person": [{"t": 0.0, "mode": "hidden"}],
                "scenes": base_scenes,
                "media_clips": [
                    {
                        "id": "v_one_big",
                        "src": str(vids[0]),
                        "media_type": "video",
                        "source": "own",
                        "layout": "full",
                        "loop": True,
                        "start": 0.0,
                        "end": 20.0,
                    }
                ],
            }
            (proj / "storyboard.json").write_text(json.dumps(sb_clustered), encoding="utf-8")
            rep1 = qa.run_qa_audit(proj, mode="plan", strict=False)
            by1 = {c["id"]: c for c in rep1["checks"]}
            self.assertEqual(by1["real_video_broll_ratio"]["severity"], "pass")
            self.assertEqual(by1["broll_segment_count"]["severity"], "fail")
            self.assertEqual(by1["broll_max_drought_gap"]["severity"], "fail")

            # 情况 2：4 段实拍均匀分布（4 × 5.2s = 20.8s / 68s = 30.6%，4 段，最大空窗 13.6s <= 18s）
            sb_good = {
                "meta": {"width": 1920, "height": 1080, "duration": 68.0, "no_presenter": True},
                "person": [{"t": 0.0, "mode": "hidden"}],
                "scenes": base_scenes,
                "media_clips": [
                    {"id": "v1", "src": str(vids[0]), "media_type": "video", "source": "own", "layout": "full", "start": 3.0, "end": 8.2},
                    {"id": "v2", "src": str(vids[1]), "media_type": "video", "source": "own", "layout": "full", "start": 20.0, "end": 25.2},
                    {"id": "v3", "src": str(vids[2]), "media_type": "video", "source": "own", "layout": "full", "start": 38.0, "end": 43.2},
                    {"id": "v4", "src": str(vids[3]), "media_type": "video", "source": "own", "layout": "full", "start": 55.0, "end": 60.2},
                ],
            }
            (proj / "storyboard.json").write_text(json.dumps(sb_good), encoding="utf-8")
            rep2 = qa.run_qa_audit(proj, mode="plan", strict=False)
            by2 = {c["id"]: c for c in rep2["checks"]}
            self.assertEqual(by2["broll_presence"]["severity"], "pass")
            self.assertEqual(by2["real_video_broll_ratio"]["severity"], "pass")
            self.assertEqual(by2["broll_segment_count"]["severity"], "pass")
            self.assertEqual(by2["broll_max_drought_gap"]["severity"], "pass")

    def test_unfocused_wide_ui_screenshot_and_weak_zoom_blocked_by_gate2(self) -> None:
        """硬要求二反面验毒：把宽屏界面截图缩在框里亮红框（无聚焦），或只做 1.08x 假放大，铁闸 2 必须精准拦截！"""
        with tempfile.TemporaryDirectory(prefix="koubo_ui_poison_") as td:
            proj = Path(td) / "ui_poison"
            proj.mkdir(parents=True)
            _make_wide_ui_screenshot(proj / "assets" / "receipts" / "workbuddy_official_home.png")
            sb = {
                "meta": {"aspect": "16:9", "width": 1920, "height": 1080, "duration": 6.0},
                "scenes": [
                    {"id": "s1_unfocused_box", "renderer": "s1_unfocused_box", "start": 0.0, "end": 3.0, "camera_motion": "none"},
                    {"id": "s2_weak_zoom", "renderer": "s2_weak_zoom", "start": 3.0, "end": 6.0, "camera_motion": "none"},
                ],
            }
            (proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
            (proj / "scenes.js").write_text(
                r"""
                (function () {
                  const KC = window.KouboCanvas;
                  const el = KC.el;
                  // S1: 复现旧版 WorkBuddy 缺陷 —— 把 2560x1440 宽屏截图缩在 960x540 框里只套红框，无任何聚焦放大
                  KC.defineScene("s1_unfocused_box", function (ctx) {
                    const p = KC.settle(ctx.localT, 0.2, 0.4);
                    return el("div", { style: { position: "absolute", inset: "0", background: "#F7FAF9" } },
                      el("div", {
                        "data-koubo-subject": "1",
                        style: { position: "absolute", left: "120px", top: "140px", width: "960px", height: "540px", overflow: "hidden", borderRadius: "20px" }
                      },
                        el("img", { src: ctx.resolveAsset("assets/receipts/workbuddy_official_home.png"), style: { width: "100%", height: "100%", objectFit: "cover" } }),
                        el("div", { style: { position: "absolute", right: "40px", top: "90px", width: "180px", height: "42px", border: "3px solid #E5484D", opacity: p.toFixed(3) } })
                      )
                    );
                  });
                  // S2: 企图用 1.08x 假缩放糊弄过关
                  KC.defineScene("s2_weak_zoom", function (ctx) {
                    const ui = el("img", {
                      src: ctx.resolveAsset("assets/receipts/workbuddy_official_home.png"),
                      style: { width: "100%", height: "100%", objectFit: "cover" }
                    });
                    return ctx.cursorFocusZoom(ui, {
                      stops: [
                        { t: 0.0, zoom: 1.0, focusX: 0.5, focusY: 0.5 },
                        { t: 0.5, moveDur: 0.4, zoom: 1.08, focusX: 0.72, focusY: 0.35 }
                      ]
                    });
                  });
                })();
                """,
                encoding="utf-8",
            )
            _write_blind_review(proj)
            rep = run_acceptance_gate(proj, require_blind_review=True, sample_fps=4.0, write=True)
            g2_by_id = {c["id"]: c for c in rep["gates"]["gate2"]["checks"]}
            self.assertEqual(g2_by_id["gate2_ui_focus_readability"]["severity"], "fail")
            self.assertIn("s1_unfocused_box", g2_by_id["gate2_ui_focus_readability"]["detail"])
            self.assertIn("s2_weak_zoom", g2_by_id["gate2_ui_focus_readability"]["detail"])

    def test_consecutive_cursor_zoom_blocked_by_gate1_and_visual_script(self) -> None:
        """防矫枉过正验毒：连续重复鼠标跟焦推近，必须被铁闸 1 冷却锁与画面稿校验同时精准拦截！"""
        with tempfile.TemporaryDirectory(prefix="koubo_ui_cooldown_") as td:
            proj = Path(td) / "cooldown_proj"
            proj.mkdir(parents=True)
            sb = {
                "meta": {"aspect": "16:9", "width": 1920, "height": 1080, "duration": 9.0},
                "scenes": [
                    {"id": "s01", "renderer": "s01", "start": 0.0, "end": 3.0, "ui_focus_mode": "cursor_zoom"},
                    {"id": "s02", "renderer": "s02", "start": 3.0, "end": 6.0, "ui_focus_mode": "cursor_zoom"},
                    {"id": "s03", "renderer": "s03", "start": 6.0, "end": 9.0, "ui_focus_mode": "cursor_zoom"},
                ],
            }
            (proj / "storyboard.json").write_text(json.dumps(sb), encoding="utf-8")
            (proj / "scenes.js").write_text(
                r"""
                (function () {
                  const KC = window.KouboCanvas;
                  KC.defineScene("s01", (ctx) => ctx.cursorFocusZoom(KC.el("div"), { stops: [{ t: 0, zoom: 1 }, { t: 0.4, zoom: 1.8 }] }));
                  KC.defineScene("s02", (ctx) => ctx.cursorFocusZoom(KC.el("div"), { stops: [{ t: 0, zoom: 1 }, { t: 0.4, zoom: 1.8 }] }));
                  KC.defineScene("s03", (ctx) => ctx.cursorFocusZoom(KC.el("div"), { stops: [{ t: 0, zoom: 1 }, { t: 0.4, zoom: 1.8 }] }));
                })();
                """,
                encoding="utf-8",
            )
            g1 = run_gate1_static_code_audit(proj, sb)
            by_id = {c["id"]: c for c in g1["checks"]}
            self.assertEqual(g1["status"], "fail")
            self.assertEqual(by_id["gate1_ui_focus_variety_cooldown"]["severity"], "fail")
            self.assertIn("s01→s02", by_id["gate1_ui_focus_variety_cooldown"]["detail"])

            # 同步验证 visual_script 阶段也能前置拦截连续 cursor_zoom
            (proj / "subtitles.json").write_text(
                json.dumps([
                    {"start": 0.0, "end": 3.0, "text": "打开模型菜单看第一项"},
                    {"start": 3.0, "end": 6.0, "text": "接着点开第二项设置"},
                ], ensure_ascii=False),
                encoding="utf-8",
            )
            vs = {
                "version": 1,
                "project": "cooldown_proj",
                "meta": {"aspect": "16:9", "duration": 6.0},
                "art_direction": {"concept": "清爽科技白与炭黑对照", "material_and_lighting": "柔和棚拍光"},
                "shots": [
                    {
                        "id": "s01", "start": 0.0, "end": 3.0, "said": "打开模型菜单看第一项",
                        "visual_vision": "完整工作台展示并由鼠标跟焦推近锁定模型列表第一项",
                        "lexicon_refs": ["#028"],
                        "ui_focus_mode": "cursor_zoom",
                        "attention": {"expect": "怎么选模型", "focus": "菜单首项", "before": "全景界面", "cue": "c1", "after": "推进看清选项", "handoff": "切设置页"},
                        "speech_cues": [{"id": "c1", "at_word": "模型", "t": 0.6, "duration": 0.4, "action": "推进菜单"}],
                    },
                    {
                        "id": "s02", "start": 3.0, "end": 6.0, "said": "接着点开第二项设置",
                        "visual_vision": "设置界面展示并再次连续使用鼠标跟焦推近锁定开关",
                        "lexicon_refs": ["#028"],
                        "ui_focus_mode": "cursor_zoom",
                        "attention": {"expect": "怎么关省电", "focus": "设置开关", "before": "完整设置页", "cue": "c2", "after": "推进开关", "handoff": "收尾"},
                        "speech_cues": [{"id": "c2", "at_word": "设置", "t": 3.8, "duration": 0.4, "action": "推进设置"}],
                    },
                ],
            }
            val = visual_script.validate_visual_script(proj, script_data=vs)
            self.assertFalse(val["ok"])
            self.assertTrue(any("cursor_zoom" in e for e in val["errors"]))

    def test_four_mode_ui_focus_rotation_passes_all_4_gates_and_mobile_thumb(self) -> None:
        """正面全链路验收：四招工具箱轮换（鼠标跟焦→卡片剥离→去噪特写→聚光大构图），真实 Chrome 四道铁闸全绿通过并输出手机缩略图！"""
        with tempfile.TemporaryDirectory(prefix="koubo_ui_4modes_") as td:
            proj = Path(td) / "ui_4modes"
            proj.mkdir(parents=True)
            _make_wide_ui_screenshot(proj / "assets" / "receipts" / "workbuddy_official_home.png")
            sb = {
                "meta": {"aspect": "16:9", "width": 1920, "height": 1080, "duration": 12.0},
                "scenes": [
                    {"id": "s01", "renderer": "s01", "start": 0.0, "end": 3.0, "camera_motion": "none", "ui_focus_mode": "cursor_zoom"},
                    {"id": "s02", "renderer": "s02", "start": 3.0, "end": 6.0, "camera_motion": "none", "ui_focus_mode": "card_pullout"},
                    {"id": "s03", "renderer": "s03", "start": 6.0, "end": 9.0, "camera_motion": "none", "ui_focus_mode": "clean_closeup"},
                    {"id": "s04", "renderer": "s04", "start": 9.0, "end": 12.0, "camera_motion": "none", "ui_focus_mode": "spotlight_crop"},
                ],
            }
            (proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
            (proj / "scenes.js").write_text(
                r"""
                (function () {
                  const KC = window.KouboCanvas;
                  const el = KC.el;

                  // S1 · 招式 A: cursorFocusZoom（全景定位 -> 鼠标移向选项同步推近 2.05x -> 稳停阅读）
                  KC.defineScene("s01", function (ctx) {
                    const ui = el("img", {
                      src: ctx.resolveAsset("assets/receipts/workbuddy_official_home.png"),
                      style: { width: "100%", height: "100%", objectFit: "cover", display: "block" }
                    });
                    return ctx.cursorFocusZoom(ui, {
                      id: "s01",
                      cursorFrom: [0.35, 0.72],
                      stops: [
                        { t: 0.0, zoom: 1.0, focusX: 0.5, focusY: 0.5 },
                        { t: 0.45, moveDur: 0.48, zoom: 2.05, focusX: 0.76, focusY: 0.30, cursorX: 0.76, cursorY: 0.30, clickAt: 0.96, spotRect: { x: 0.58, y: 0.22, w: 0.36, h: 0.14, r: 14 }, ringColor: "#E5484D", dimAmount: 0.48 }
                      ]
                    });
                  });

                  // S2 · 招式 B: uiCardPullout（完整界面柔焦退后 -> 大字倍率卡剥离浮出，零镜头缩放）
                  KC.defineScene("s02", function (ctx) {
                    const p = KC.settle(ctx.localT, 0.35, 0.42);
                    return ctx.uiCardPullout({
                      background: "assets/receipts/workbuddy_official_home.png",
                      progress: p,
                      polarity: "dark",
                      cardWidth: 1180,
                      cardHeight: 460,
                      badge: "旗舰消耗倍率",
                      accentColor: "#E5484D",
                      fromRect: { x: 0.58, y: 0.34, w: 0.35, h: 0.20 },
                      pullout: el("div", { style: { padding: "92px 54px 48px", display: "flex", justifyContent: "space-between", alignItems: "center" } },
                        el("div", { style: { fontSize: "64px", fontWeight: "900", color: "#FFFFFF" } }, "极致旗舰档"),
                        el("div", { className: "kb-mono", style: { fontSize: "124px", fontWeight: "900", color: "#F87171" } }, "1.58×")
                      )
                    });
                  });

                  // S3 · 招式 C: uiCleanCloseup（去噪极简特写重绘，大字号清爽交互）
                  KC.defineScene("s03", function (ctx) {
                    const p = KC.settle(ctx.localT, 0.18, 0.38);
                    const pPick = KC.settle(ctx.localT, 0.85, 0.32);
                    return el("div", { style: { position: "absolute", inset: "0", background: "#F7FAF9", display: "flex", alignItems: "center", justifyContent: "center" } },
                      ctx.uiCleanCloseup({
                        title: "WorkBuddy 轻量档位",
                        badge: "省额首选",
                        polarity: "light",
                        width: 1240,
                        progress: p,
                        accentColor: "#00B578",
                      },
                        el("div", { style: { display: "flex", justifyContent: "space-between", alignItems: "center", padding: "30px 36px", borderRadius: "20px", background: pPick > 0.4 ? "rgba(0,181,120,0.12)" : "#F8FAFC", border: `3px solid ${pPick > 0.4 ? "#00B578" : "#E2E8F0"}` } },
                          el("div", { style: { fontSize: "54px", fontWeight: "900", color: "#111827" } }, "⚡ 快速 / Flash 轻量模型"),
                          el("div", { className: "kb-mono", style: { fontSize: "76px", fontWeight: "900", color: "#00B578" } }, "0.06×")
                        )
                      )
                    );
                  });

                  // S4 · 招式 D: uiSpotlightCrop（局部大构图 + 聚光灯压暗，纹丝不动稳如磐石）
                  KC.defineScene("s04", function (ctx) {
                    const p = KC.settle(ctx.localT, 0.32, 0.42);
                    return ctx.uiSpotlightCrop({
                      id: "s04",
                      src: "assets/receipts/workbuddy_official_home.png",
                      fit: "cover",
                      cropScale: 1.75,
                      cropFocusX: 0.76,
                      cropFocusY: 0.25,
                      spotRect: { x: 0.58, y: 0.14, w: 0.36, h: 0.20, r: 16 },
                      ringColor: "#00B578",
                      dimAmount: 0.62,
                      progress: p,
                    });
                  });
                })();
                """,
                encoding="utf-8",
            )
            _write_blind_review(proj)

            rep = run_acceptance_gate(proj, require_blind_review=True, sample_fps=4.0, write=True)
            self.assertEqual(rep["status"], "pass", msg=f"Unexpected failures: {rep['blocking_reasons']}")
            self.assertEqual(rep["gates"]["gate1"]["status"], "pass")
            self.assertEqual(rep["gates"]["gate2"]["status"], "pass")
            self.assertEqual(rep["gates"]["gate3"]["status"], "pass")
            self.assertEqual(rep["gates"]["gate4"]["status"], "pass")
            # 确认手机缩略图可读检查图已产出
            mob_jpg = Path(rep["gates"]["gate2"]["mobile_thumb_jpg"])
            self.assertTrue(mob_jpg.is_file())
            # 确认四招都被 Gate 2 精确识别
            summary = rep["gates"]["gate2"]["ui_focus_summary"]
            self.assertEqual(summary.get("s01"), ["cursor_zoom"])
            self.assertEqual(summary.get("s02"), ["card_pullout"])
            self.assertEqual(summary.get("s03"), ["clean_closeup"])
            self.assertEqual(summary.get("s04"), ["spotlight_crop"])

    def test_vibe_voiceover_explainer_blocks_silent_zero_broll_without_waiver(self) -> None:
        """防止借口用 Vibe 纯 3D 管线替配音解说长片绕过实拍空镜红线。"""
        with tempfile.TemporaryDirectory(prefix="koubo_vibe_broll_gate_") as td:
            proj = Path(td) / "vibe_explainer"
            out_dir = proj / "output"
            out_dir.mkdir(parents=True)
            (out_dir / "preview_sheet.jpg").write_bytes(b"\xff\xd8\xff")
            # 写一个 24 秒配音 WAV + minimal film.js（不带 brollWaiver）
            sr = 16000
            n = sr * 24
            with wave.open(str(proj / "voice_master.wav"), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(np.zeros(n, dtype=np.int16).tobytes())
            (proj / "subtitles.json").write_text(
                json.dumps([{"start": 0.0, "end": 4.0, "text": "这是一条二十四秒的配音解说测试"}], ensure_ascii=False),
                encoding="utf-8",
            )
            (proj / "film.js").write_text(
                "window.VibeKit.defineFilm({ meta: { duration: 24, audioMode: 'voice' }, setup() {}, render() {} });\n",
                encoding="utf-8",
            )
            r = subprocess.run(
                [sys.executable, str(ROOT / "vibe.py"), "render", str(proj), "--approved"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(r.returncode, 2)
            self.assertIn("[BROLL GATE BLOCKED]", r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
