"""关键台词秒级实帧兑现验货 + 六招零晕眩组件 + 活水增量防偷懒机制专项测试。

验证四大核心能力：
1. 反面验毒：1.0x 假聚光蓝框、双鼠标打架、口播报数仍停 0.0、对比句下半屏空黑干等，全部精准拦截；
2. 正面全链路：新组件 chartTrackTour（单次进局轨道平移漫游）与 uiSliceRelay（真界面底证破屏放大接力）在真实 Chrome 通过四道铁闸并产出 output/payoff_audit_sheet.jpg；
3. 活水增量防偷懒（素材）：允许合理搭配老素材，但 100% 吃老本（0 新素材）被硬阻断；带入 >=2 份历史 0 次新素材则全绿通过并生成 output/fresh_assets_audit.jpg；
4. 活水增量防偷懒（组件）：允许自由复用旧组件，但长片零新组件或空壳申报被铁闸 1 硬阻断。
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from koubo import qa  # noqa: E402
from koubo.acceptance_gate import run_acceptance_gate, run_gate1_static_code_audit  # noqa: E402
from koubo.config import resolve_ffmpeg_binaries  # noqa: E402
from koubo.stock import record_project_broll_usage  # noqa: E402


def _make_dummy_video(path: Path, dur: float = 5.0, w: int = 1280, h: int = 720, seed_hue: int = 20) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    cmd = [
        ffmpeg_bin, "-y", "-v", "error",
        "-f", "lavfi", "-i", f"testsrc2=size={w}x{h}:rate=30:duration={dur}",
        "-vf", f"hue=h={seed_hue}",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-an",
        str(path),
    ]
    subprocess.run(cmd, check=True)
    return path


def _make_benchmark_chart(path: Path, w: int = 1920, h: int = 1080) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = np.full((h, w, 3), (255, 255, 255), dtype=np.uint8)
    bars = [
        ("Terminal-Bench", 30.0, 260),
        ("DeepSWE v1.1", 74.2, 680),
        ("CyberGym", 88.1, 1100),
        ("Automation", 54.8, 1520),
    ]
    for label, val, cx in bars:
        bh = int(val * 6.5)
        cv2.rectangle(img, (cx - 60, 860 - bh), (cx + 10, 860), (235, 99, 37), -1)
        cv2.rectangle(img, (cx + 20, 860 - int(bh * 0.82)), (cx + 80, 860), (200, 195, 190), -1)
        cv2.putText(img, f"{val:.1f}", (cx - 58, 842 - bh), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (20, 25, 35), 3, cv2.LINE_AA)
        cv2.putText(img, label, (cx - 95, 920), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (35, 40, 50), 2, cv2.LINE_AA)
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
                    "restraint_no_slop": {"score": 5, "evidence": "单次进局轨道横扫与破屏切片接力克制稳重，无来回缩放晕动"},
                    "focus_and_hierarchy": {"score": 5, "evidence": "所有柱状图分数与模型倍率均大字直读，360px 手机小窗零眯眼"},
                    "causal_word_sync": {"score": 5, "evidence": "所有关键数字与对比均在口播落点毫秒准时落稳，零 0.0 滞后"},
                    "craft_and_aesthetics": {"score": 5, "evidence": "真界面柔化底证搭配高对比大字切片质感扎实，无廉价塑料感"},
                    "hook_and_pacing": {"score": 5, "evidence": "开场瞬间建立高对比核心视觉，全程停稳阅读窗充足"},
                    "cleanliness_readability": {"score": 5, "evidence": "零双鼠标、零字幕压盖、零空黑干等、零叠字裁切"},
                },
                "summary": "六招聚焦与秒级视觉兑现全部达标，通过验收",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


class TestPayoffAndIncrementGates(unittest.TestCase):
    def test_fake_1x_spotlight_double_cursor_lagging_zero_and_bottom_void_all_blocked(self) -> None:
        """反面验毒：1.0x 假聚光蓝框、双鼠标打架、滞后 0.0、下半屏空黑干等，全部必须精准拦截！"""
        with tempfile.TemporaryDirectory(prefix="koubo_payoff_poison_") as td:
            proj = Path(td) / "proj"
            proj.mkdir(parents=True)
            chart = _make_benchmark_chart(proj / "assets" / "own" / "benchmark_chart.png")

            (proj / "subtitles.json").write_text(
                json.dumps(
                    [
                        {"start": 0.0, "end": 3.0, "text": "看这组国产模型跑分柱状图"},
                        {"start": 3.0, "end": 6.0, "text": "WorkBuddy 列表里的 DeepSeek-V4.1-Flash"},
                        {"start": 6.0, "end": 9.0, "text": "安全演练干到 88.1 分"},
                        {"start": 9.0, "end": 12.0, "text": "顶档跑一次够它跑快十五回"},
                    ],
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            (proj / "scenes.js").write_text(
                r"""
                const KC = window.KouboCanvas;
                // 毒点 1：1.0x 假聚光蓝框（根本没放大）
                KC.defineScene("s01", function (ctx) {
                  return ctx.uiSpotlightCrop({
                    src: ctx.data.chart_src,
                    cropScale: 1.0,
                    cropFocusX: 0.5,
                    cropFocusY: 0.5,
                    spotRect: { x: 0.25, y: 0.1, w: 0.2, h: 0.12, r: 8 },
                    ringColor: "#3B82F6",
                    progress: KC.settle(ctx.localT, 0.2, 0.35),
                  });
                });
                // 毒点 2：原录屏自带鼠标却叠加假鼠标光标
                KC.defineScene("s02", function (ctx) {
                  const box = ctx.el("img", {
                    src: ctx.resolveAsset(ctx.data.chart_src),
                    dataset: { kouboUiScreen: "1", kouboNativeCursor: "1" },
                    style: { width: "100%", height: "100%", objectFit: "contain" },
                  });
                  return ctx.cursorFocusZoom(box, {
                    stops: [
                      { t: 0.0, zoom: 1.0, cx: 0.4, cy: 0.5 },
                      { t: 0.7, moveDur: 0.4, zoom: 1.85, focusX: 0.5, focusY: 0.5, cx: 0.5, cy: 0.5, click: true },
                    ],
                  });
                });
                // 毒点 3：嘴里报 88.1 时屏幕仍停留在 0.0
                KC.defineScene("s03", function (ctx) {
                  const p = KC.settle(ctx.localT, 0.1, 0.3);
                  return ctx.el("div", { style: { position: "absolute", inset: "0", background: "#FFFFFF", display: "flex", alignItems: "center", justifyContent: "space-between", padding: "0 140px", fontFamily: "var(--kb-font-sans)" } },
                    ctx.el("div", { style: { fontSize: "64px", fontWeight: "900", color: "#0F172A", opacity: p } }, "安全演练 CyberGym"),
                    ctx.el("div", { style: { fontSize: "96px", fontWeight: "900", color: "#2563EB" } }, "0.0"),
                  );
                });
                // 毒点 4：说到“十五回”时下半屏一整片纯黑空洞
                KC.defineScene("s04", function (ctx) {
                  const p = KC.settle(ctx.localT, 0.1, 0.3);
                  return ctx.el("div", { style: { position: "absolute", inset: "0", background: "#0A0E16", padding: "64px 100px", fontFamily: "var(--kb-font-sans)" } },
                    ctx.el("div", { style: { fontSize: "88px", fontWeight: "900", color: "#38BDF8", opacity: p } }, "0.11x  比地板档只贵一点点"),
                  );
                });
                """,
                encoding="utf-8",
            )
            sb = {
                "meta": {"aspect": "16:9", "width": 1920, "height": 1080, "duration": 12.0, "no_presenter": True},
                "scenes": [
                    {"id": "s01", "renderer": "s01", "start": 0.0, "end": 3.0, "ui_focus_mode": "spotlight_crop", "data": {"chart_src": str(chart)}},
                    {"id": "s02", "renderer": "s02", "start": 3.0, "end": 6.0, "ui_focus_mode": "cursor_zoom", "has_native_cursor": True, "data": {"chart_src": str(chart)}},
                    {"id": "s03", "renderer": "s03", "start": 6.0, "end": 9.0, "data": {}},
                    {"id": "s04", "renderer": "s04", "start": 9.0, "end": 12.0, "data": {}},
                ],
                "payoff_manifest": [
                    {"at_sec": 8.1, "label": "88.1", "spoken": "安全演练干到 88.1 分", "expected_tokens": ["88.1"]},
                    {"at_sec": 11.0, "label": "十五回", "spoken": "顶档跑一次够它跑快十五回", "expected_tokens": ["15"], "check_void": True},
                ],
            }
            (proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
            _write_blind_review(proj)

            rep = run_acceptance_gate(proj, require_blind_review=True, sample_fps=4.0, write=True)
            self.assertEqual(rep["status"], "fail")
            g1_by = {c["id"]: c for c in rep["gates"]["gate1"]["checks"]}
            g2_by = {c["id"]: c for c in rep["gates"]["gate2"]["checks"]}
            self.assertEqual(g1_by["gate1_native_cursor_conflict"]["severity"], "fail")
            self.assertEqual(g2_by["gate2_ui_focus_readability"]["severity"], "fail")
            self.assertEqual(g2_by["gate2_double_cursor_and_subtitle_safe"]["severity"], "fail")
            self.assertEqual(g2_by["gate2_key_payoff_delivery"]["severity"], "fail")
            self.assertTrue((proj / "output" / "payoff_audit_sheet.jpg").is_file())

    def test_chart_track_tour_and_ui_slice_relay_pass_all_gates_with_payoff_sheet(self) -> None:
        """正面验收：新组件 chartTrackTour + uiSliceRelay 在真实 Chrome 通过全部铁闸并产出秒级验货拼图！"""
        with tempfile.TemporaryDirectory(prefix="koubo_payoff_pass_") as td:
            proj = Path(td) / "proj"
            proj.mkdir(parents=True)
            chart = _make_benchmark_chart(proj / "assets" / "own" / "benchmark_chart.png")

            (proj / "subtitles.json").write_text(
                json.dumps(
                    [
                        {"start": 0.0, "end": 3.0, "text": "软件工程冲到 74.2"},
                        {"start": 3.0, "end": 6.0, "text": "安全演练干到 88.1"},
                        {"start": 6.0, "end": 10.0, "text": "重点盯 DeepSeek-V4.1-Flash 只要 0.11 倍，够跑十五回"},
                    ],
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            (proj / "scenes.js").write_text(
                r"""
                const KC = window.KouboCanvas;
                KC.defineScene("s01", function (ctx) {
                  return ctx.chartTrackTour({
                    src: ctx.data.chart_src,
                    overviewDur: 0.35,
                    enterDur: 0.40,
                    panDur: 0.35,
                    zoom: 2.25,
                    stops: [
                      {
                        id: "swe",
                        shortLabel: "软件工程",
                        at: 0.85,
                        focusX: 0.36,
                        focusY: 0.54,
                        spotRect: { x: 0.27, y: 0.22, w: 0.18, h: 0.68, r: 16 },
                        callout: { eyebrow: "软件工程 · DeepSWE v1.1", numValue: 74.2, decimals: 1, delta: "全场第一", accent: "#2563EB" },
                      },
                      {
                        id: "cyber",
                        shortLabel: "安全演练",
                        at: 3.85,
                        focusX: 0.58,
                        focusY: 0.50,
                        spotRect: { x: 0.49, y: 0.16, w: 0.18, h: 0.74, r: 16 },
                        callout: { eyebrow: "安全演练 · CyberGym", numValue: 88.1, decimals: 1, delta: "全场第一", accent: "#2563EB" },
                      },
                    ],
                  });
                });
                KC.defineScene("s02", function (ctx) {
                  const lt = ctx.localT;
                  const fP = KC.settle(lt, 1.0, 0.35);
                  const footer = ctx.el("div", {
                    style: {
                      padding: "20px 28px", borderRadius: "18px", background: "rgba(37,99,235,0.18)",
                      border: "1.5px solid rgba(56,189,248,0.45)", display: "flex", alignItems: "center",
                      justifyContent: "space-between", fontFamily: "var(--kb-font-sans)",
                    },
                  },
                    ctx.el("div", { style: { fontSize: "34px", fontWeight: "900", color: "#F8FAFC" } }, "顶档跑 1 次 = 它跑 15 回"),
                    ctx.el("div", { style: { fontSize: "44px", fontWeight: "900", color: "#38BDF8" } }, "≈ 15×"),
                  );
                  return ctx.uiSliceRelay({
                    bgSrc: ctx.data.chart_src,
                    header: "WorkBuddy 消耗档位 · 重点推荐",
                    provenance: "真实倍率核验",
                    slices: [
                      { id: "glm", title: "GLM-5.3-Flash", subtitle: "地板档 · 日常简单活", value: "0.08x", accent: "#94A3B8", active: false, progress: 1 },
                      { id: "ds", title: "DeepSeek-V4.1-Flash", subtitle: "专业工程主力 · 够省底子稳", value: "0.11x", badge: "最容易漏掉的王牌", accent: "#38BDF8", active: true, progress: KC.settle(lt, 0.12, 0.32) },
                    ],
                    footer,
                    footerProgress: fP,
                  });
                });
                """,
                encoding="utf-8",
            )
            sb = {
                "meta": {
                    "aspect": "16:9", "width": 1920, "height": 1080, "duration": 10.0, "no_presenter": True,
                    "require_new_components": True,
                    "new_components": [
                        {"name": "柱状图单次进局轨道漫游", "symbol": "chartTrackTour"},
                        {"name": "真界面底证破屏放大接力切片", "symbol": "uiSliceRelay"},
                    ],
                },
                "scenes": [
                    {"id": "s01", "renderer": "s01", "start": 0.0, "end": 6.0, "ui_focus_mode": "chart_tour", "data": {"chart_src": str(chart)}},
                    {"id": "s02", "renderer": "s02", "start": 6.0, "end": 10.0, "ui_focus_mode": "slice_relay", "data": {"chart_src": str(chart)}},
                ],
                "payoff_manifest": [
                    {"at_sec": 2.2, "label": "74.2", "spoken": "软件工程冲到 74.2", "expected_tokens": ["74.2"]},
                    {"at_sec": 5.0, "label": "88.1", "spoken": "安全演练干到 88.1", "expected_tokens": ["88.1"]},
                    {"at_sec": 8.6, "label": "0.11x+15回", "spoken": "只要 0.11 倍，够跑十五回", "expected_tokens": ["0.11x", "15"], "check_void": True},
                ],
            }
            (proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
            _write_blind_review(proj)

            rep = run_acceptance_gate(proj, require_blind_review=True, sample_fps=4.0, write=True)
            self.assertEqual(rep["status"], "pass", f"阻塞项: {rep['blocking_reasons']}")
            self.assertTrue((proj / "output" / "payoff_audit_sheet.jpg").is_file())
            self.assertTrue((proj / "output" / "mobile_thumb_check.jpg").is_file())

    def test_living_water_fresh_material_and_new_component_increment(self) -> None:
        """活水增量防偷懒测试：允许搭配老素材与旧组件，但零新增网搜素材或零新组件均被精准拦截！"""
        with tempfile.TemporaryDirectory(prefix="koubo_living_water_") as td:
            root = Path(td)
            ledger_fp = root / "broll_usage_ledger.json"
            lib_dir = root / "broll_library"
            lib_dir.mkdir(parents=True)

            # 创建 1 份老素材（假装在 5 片之前用过，已过近 4 片冷却，所以跨片冷却放行）+ 2 份全新网搜素材
            old_clip = _make_dummy_video(root / "old_office.mp4", dur=5.0, seed_hue=15)
            fresh_1 = _make_dummy_video(root / "proj" / "assets" / "stock" / "fresh_coding_01.mp4", dur=5.0, seed_hue=110)
            fresh_2 = _make_dummy_video(root / "proj" / "assets" / "stock" / "fresh_team_02.mp4", dur=5.0, seed_hue=230)
            own_1 = _make_dummy_video(root / "proj" / "assets" / "own" / "user_screen.mp4", dur=5.0, seed_hue=310)

            record_project_broll_usage("hist_p1", [old_clip], ledger_path=ledger_fp)
            for k in range(2, 7):
                dummy_h = _make_dummy_video(root / f"hist_{k}.mp4", dur=2.0, seed_hue=k * 37)
                record_project_broll_usage(f"hist_p{k}", [dummy_h], ledger_path=ledger_fp)

            proj = root / "proj"
            (proj / "scenes.js").write_text("// empty", encoding="utf-8")
            (proj / "subtitles.json").write_text("[]", encoding="utf-8")
            scenes_45s = [
                {"id": f"s{i + 1:02d}", "renderer": f"s{i + 1:02d}", "start": i * 7.5, "end": (i + 1) * 7.5, "data": {}}
                for i in range(6)
            ]

            # 情况 A：100% 吃老本（只用老库素材，0 份新找素材） -> fresh_material_increment 必须 FAIL！
            sb_lazy = {
                "meta": {"width": 1920, "height": 1080, "duration": 45.0, "no_presenter": True},
                "person": [{"t": 0.0, "mode": "hidden"}],
                "scenes": scenes_45s,
                "media_clips": [
                    {"id": "c1", "src": str(old_clip), "media_type": "video", "source": "stock", "layout": "full", "start": 2.0, "end": 7.0},
                    {"id": "c2", "src": str(own_1), "media_type": "video", "source": "own", "layout": "full", "start": 16.0, "end": 21.0},
                ],
            }
            (proj / "storyboard.json").write_text(json.dumps(sb_lazy), encoding="utf-8")
            rep_lazy = qa.run_qa_audit(proj, mode="plan", strict=False, broll_ledger_path=ledger_fp, library_dir=lib_dir)
            by_lazy = {c["id"]: c for c in rep_lazy["checks"]}
            self.assertEqual(by_lazy["fresh_material_increment"]["severity"], "fail")

            # 情况 B：老素材合理搭配 + 2 份历史 0 次的全新网搜素材 -> PASS 且生成 output/fresh_assets_audit.jpg！
            sb_mixed = {
                "meta": {"width": 1920, "height": 1080, "duration": 45.0, "no_presenter": True},
                "person": [{"t": 0.0, "mode": "hidden"}],
                "scenes": scenes_45s,
                "media_clips": [
                    {"id": "c_old", "src": str(old_clip), "media_type": "video", "source": "stock", "layout": "full", "start": 2.0, "end": 6.5},
                    {"id": "c_new1", "src": str(fresh_1), "media_type": "video", "source": "stock", "layout": "full", "start": 14.0, "end": 18.5},
                    {"id": "c_new2", "src": str(fresh_2), "media_type": "video", "source": "stock", "layout": "full", "start": 28.0, "end": 32.5},
                    {"id": "c_own", "src": str(own_1), "media_type": "video", "source": "own", "layout": "full", "start": 38.0, "end": 42.5},
                ],
            }
            (proj / "storyboard.json").write_text(json.dumps(sb_mixed), encoding="utf-8")
            rep_mixed = qa.run_qa_audit(proj, mode="plan", strict=False, broll_ledger_path=ledger_fp, library_dir=lib_dir)
            by_mixed = {c["id"]: c for c in rep_mixed["checks"]}
            self.assertEqual(by_mixed["fresh_material_increment"]["severity"], "pass")
            self.assertTrue((proj / "output" / "fresh_assets_audit.jpg").is_file())

            # 情况 C：45 秒真实项目零新组件申报 -> 铁闸 1 必须阻断；申报未使用的空壳组件也必须阻断！
            g1_zero = run_gate1_static_code_audit(proj, sb_mixed)
            g1_zero_by = {c["id"]: c for c in g1_zero["checks"]}
            self.assertEqual(g1_zero_by["gate1_new_component_increment"]["severity"], "fail")

            sb_hollow = dict(sb_mixed)
            sb_hollow["meta"] = {**sb_mixed["meta"], "new_components": [{"name": "空壳组件", "symbol": "neverCalledFn"}]}
            g1_hollow = run_gate1_static_code_audit(proj, sb_hollow)
            g1_hollow_by = {c["id"]: c for c in g1_hollow["checks"]}
            self.assertEqual(g1_hollow_by["gate1_new_component_increment"]["severity"], "fail")


if __name__ == "__main__":
    unittest.main()
