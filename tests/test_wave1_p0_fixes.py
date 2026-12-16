"""里程碑 1（Wave 1）P0 硬伤修复与反单项目过拟合回归测试。"""

from __future__ import annotations

import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
for _p in (str(ROOT), str(SRC)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from koubo import audio, jianying, qa, sfx, sound_pass  # noqa: E402
from koubo.acceptance_gate import (  # noqa: E402
    _PAYOFF_TOKEN_RE,
    _build_payoff_probe_points,
    _looks_like_payoff_contrast,
)
from koubo.camera import normalize_camera_track  # noqa: E402
from koubo.config import STAGE_HTML_PATH, resolve_ffmpeg_binaries  # noqa: E402
from koubo.visual_script import _build_guided_scenes_js  # noqa: E402


def _write_voice_wav(path: Path, duration: float = 3.0, sr: int = audio.SAMPLE_RATE) -> Path:
    n = int(round(duration * sr))
    t = np.arange(n, dtype=np.float64) / sr
    sig = (0.18 * np.sin(2.0 * np.pi * 220.0 * t)).astype(np.float32)
    audio._write_stereo_wav(path, np.column_stack([sig, sig]), sr)
    return path


def _write_sfx_wav(path: Path, sr: int = audio.SAMPLE_RATE) -> Path:
    n = int(0.22 * sr)
    t = np.arange(n, dtype=np.float64) / sr
    sig = (0.3 * np.hanning(n) * np.sin(2.0 * np.pi * 1200.0 * t)).astype(np.float32)
    path.parent.mkdir(parents=True, exist_ok=True)
    audio._write_stereo_wav(path, np.column_stack([sig, sig]), sr)
    return path


class Wave1P0FixesTest(unittest.TestCase):
    # ── A1 ────────────────────────────────────────────────────────────────
    def test_cmd_match_reads_distinct_intents_without_keyerror(self) -> None:
        import make_video as mv

        with tempfile.TemporaryDirectory(prefix="koubo_match_summary_") as td:
            proj = Path(td) / "proj"
            proj.mkdir()
            summary = {
                "slots_count": 4,
                "distinct_intents_planned": 3,
                "own_assets_count": 2,
                "unique_videos_fetched": 2,
                "unique_images_fetched": 3,
                "receipts_captured": 1,
                "total_unique_assets_ready": 6,
                "local_library_total_after_promote": 12,
            }
            args = SimpleNamespace(
                project=str(proj),
                external_stock=False,
                pacing="curated",
                per_query=2,
                max_video_themes=2,
                max_image_themes=2,
                with_receipts=False,
                max_receipts=0,
                no_promote=False,
                text=None,
                own_dir=None,
                autofill_sfx=False,
            )
            with mock.patch.object(mv, "match_project_assets", return_value={"summary": summary, "plan_path": str(proj / "content_match_plan.json")}), \
                    mock.patch.object(mv, "generate_assets_sheet", return_value={"assets_sheet_jpg": "", "items": []}):
                buf = io.StringIO()
                with redirect_stdout(buf):
                    mv.cmd_match(args)
            out = buf.getvalue()
            self.assertIn("规划不重样视觉意图: 3 种", out)

            # 兼容旧摘要键回退
            legacy_summary = dict(summary)
            legacy_summary.pop("distinct_intents_planned")
            legacy_summary["distinct_effects_planned"] = 5
            with mock.patch.object(mv, "match_project_assets", return_value={"summary": legacy_summary, "plan_path": str(proj / "content_match_plan.json")}), \
                    mock.patch.object(mv, "generate_assets_sheet", return_value={"assets_sheet_jpg": "", "items": []}):
                buf2 = io.StringIO()
                with redirect_stdout(buf2):
                    mv.cmd_match(args)
            self.assertIn("规划不重样视觉意图: 5 种", buf2.getvalue())

    # ── A2 ────────────────────────────────────────────────────────────────
    def test_sound_preview_excerpt_import_and_real_export(self) -> None:
        self.assertIs(sound_pass.preview_sound_excerpt, sound_pass.render_sound_preview)
        with tempfile.TemporaryDirectory(prefix="koubo_sound_preview_") as td:
            proj = Path(td) / "proj"
            proj.mkdir()
            _write_voice_wav(proj / "voice_master.wav", duration=3.0)
            (proj / "subtitles.json").write_text(
                json.dumps([{"start": 0.0, "end": 3.0, "text": "带声预览帧检查"}], ensure_ascii=False),
                encoding="utf-8",
            )
            (proj / "scenes.js").write_text(
                'window.KouboCanvas.defineScene("s01", function (ctx) {'
                ' return ctx.el("div", {style:{position:"absolute",inset:"0",background:"#10131A",color:"#F8FAFC",'
                'fontSize:"72px",fontFamily:"KouboSans, sans-serif",display:"flex",alignItems:"center",justifyContent:"center"}}, "带声预览帧检查");'
                ' });',
                encoding="utf-8",
            )
            sb = {
                "meta": {
                    "aspect": "16:9", "width": 640, "height": 360, "fps": 12, "duration": 3.0,
                    "no_presenter": True,
                },
                "person": [{"t": 0.0, "mode": "hidden"}],
                "scenes": [{"id": "s01", "renderer": "s01", "start": 0.0, "end": 3.0, "data": {}}],
                "audio": {
                    "bgm_enabled": False,
                    "sfx_enabled": False,
                    "master_profile": "viral_explainer",
                    "skip_ebur128": True,
                },
            }
            (proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")

            res = sound_pass.preview_sound_excerpt(proj, at=1.5, duration=1.6, fps=8, force_remix=True)
            self.assertEqual(res["mode"], "video_with_final_mix")
            self.assertTrue(Path(res["video_path"]).is_file())
            self.assertGreater(Path(res["video_path"]).stat().st_size, 500)
            self.assertTrue(Path(res["audio_path"]).is_file())
            frames = list((proj / "output" / "preview_check" / "sound_frames").glob("still_*.png"))
            self.assertGreaterEqual(len(frames), 2)

    # ── A3 ────────────────────────────────────────────────────────────────
    def test_get_stage_video_frame_supports_printf_and_idx(self) -> None:
        from playwright.sync_api import sync_playwright

        errors: list[str] = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-gpu-sandbox"])
            try:
                page = browser.new_page(viewport={"width": 640, "height": 360})
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.goto(STAGE_HTML_PATH.resolve().as_uri(), wait_until="load")
                sb = {
                    "meta": {"width": 640, "height": 360, "scenes": []},
                    "scenes": [],
                    "_stage_video": {
                        "assets/own/demo.mp4": {"pattern": "file:///cache/frame_%05d.jpg", "fps": 10, "count": 20, "start": 0},
                        "assets/own/demo2.mp4": {"pattern": "file:///cache/frame_{idx}.jpg", "fps": 10, "count": 20, "start": 0, "pad": 4},
                    },
                }
                page.evaluate("sb => window.loadStoryboard(sb)", sb)
                out = page.evaluate("""() => {
                    const kc = window.KouboCanvas;
                    return [
                      kc.getStageVideoFrame("assets/own/demo.mp4", 1.20),
                      kc.getStageVideoFrame("assets/own/demo2.mp4", 0.50),
                    ];
                }""")
            finally:
                browser.close()
        self.assertEqual(errors, [])
        self.assertEqual(out[0], "file:///cache/frame_00013.jpg")
        self.assertEqual(out[1], "file:///cache/frame_0006.jpg")

    # ── A4 ────────────────────────────────────────────────────────────────
    def test_guided_scenes_js_uses_only_real_api_and_renders_in_chrome(self) -> None:
        resolved = {
            "project": "guided_demo",
            "art_direction": {"concept": "冷静档案室", "material_and_lighting": "侧逆光与纸张纹理"},
            "shots": [{
                "id": "s01",
                "start": 0.0,
                "end": 3.0,
                "said": "核心结论只有一句话",
                "visual_vision": "中心大字卡词落定",
                "camera_and_lighting": "无运镜稳态",
                "director_note": "（屏幕正中央砸落关键词，其余文字退场）",
                "attention": {
                    "expect": "等结论", "focus": "中心关键词", "before": "静止", "cue": "cue_1",
                    "after": "大字落稳", "handoff": "保持到切镜",
                },
                "lexicon_resolved": {"motions": [{
                    "id": "#001", "name_zh": "弹性入场", "name_en": "Pop-in",
                    "spec_en": ["duration 120ms; easeOutBack overshoot 1.2", "scale 0.86 -> 1.0"],
                }]},
                "speech_cues": [{
                    "id": "cue_1", "at_word": "核心结论", "local_t": 0.5, "duration": 0.45,
                    "action": "中心大字落定",
                }],
            }],
        }
        js_text = _build_guided_scenes_js(resolved)
        self.assertIn("导演备注", js_text)
        self.assertIn("屏幕正中央砸落关键词", js_text)
        self.assertIn("spec_en", js_text)
        self.assertIn("duration 120ms; easeOutBack overshoot 1.2", js_text)
        self.assertIn("ctx.cueRaw", js_text)
        self.assertIn("finishAt: true", js_text)
        self.assertIn("KC.settle", js_text)
        self.assertIn("ctx.el", js_text)
        for absent in (
            "parallaxLayer", "stampText", "evalCamera", "KC.cameraFrame",
            "ctx.parallax", "ctx.reflow", "ctx.kineticSubtitle", "zoom: 1.08", "0.85 * ctx.duration",
        ):
            self.assertNotIn(absent, js_text)

        from playwright.sync_api import sync_playwright
        errors: list[str] = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-gpu-sandbox"])
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 720})
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.goto(STAGE_HTML_PATH.resolve().as_uri(), wait_until="load")
                page.add_script_tag(content=js_text)
                sb = {
                    "meta": {"width": 1280, "height": 720, "fps": 30, "duration": 3.0, "no_presenter": True},
                    "scenes": [{
                        "id": "s01", "renderer": "s01", "start": 0.0, "end": 3.0, "said": "核心结论只有一句话",
                        "speech_cues": [{"id": "cue_1", "at_word": "核心结论", "local_t": 0.5, "t": 0.5}],
                        "data": {},
                    }],
                }
                page.evaluate("sb => window.loadStoryboard(sb)", sb)
                page.evaluate("() => window.renderAt(1.2)")
                text = page.evaluate("() => document.querySelector('#scenes-layer').innerText")
                stage_errors = page.evaluate("() => window.__kouboErrors || []")
            finally:
                browser.close()
        self.assertEqual(errors, [])
        self.assertEqual(stage_errors, [])
        self.assertIn("核心结论", text)

    # ── A5 / A6 ───────────────────────────────────────────────────────────
    def test_window_kc_math_fonts_and_stage_small_fixes(self) -> None:
        from playwright.sync_api import sync_playwright

        errors: list[str] = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-gpu-sandbox"])
            try:
                page = browser.new_page(viewport={"width": 1920, "height": 1080})
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.goto(STAGE_HTML_PATH.resolve().as_uri(), wait_until="load")
                page.add_script_tag(content=r"""
                const KC = window.KC;
                KC.defineScene("chart_scene", function (ctx) {
                  const p = KC.clamp(ctx.localT / 1.0, 0, 1);
                  const eb = KC.easeOutBack(p, 1.2);
                  return ctx.el("div", { style: { position: "absolute", inset: "0", background: "#FFFFFF" } },
                    ctx.chartTrackTour({
                      overviewDur: 0.2, enterDur: 0.25, panDur: 0.25, zoom: 2.1,
                      stops: [{ id: "a", shortLabel: "甲", at: 0.4, focusX: 0.5, focusY: 0.5 }],
                      content: ctx.el("div", { style: { width: "1920px", height: "1080px", background: "#F8FAFC", fontSize: "60px", opacity: eb } }, "柱图"),
                    })
                  );
                });
                KC.defineScene("slice_scene", function (ctx) {
                  const p = KC.clamp(ctx.localT / 1.0, 0, 1);
                  return ctx.uiSliceRelay({
                    header: "参数对比", provenance: "自检",
                    slices: [{ title: "甲方案", subtitle: "说明", value: "42%", active: true, progress: p }],
                  });
                });
                KC.defineScene("lottie_stage", function (ctx) {
                  return ctx.el("div", { style: { position: "absolute", inset: "0", background: "#10131A", color: "#fff", fontSize: "84px", fontWeight: "900", display: "flex", alignItems: "center", justifyContent: "center", fontFamily: "var(--kb-font-sans)" } }, "0.0");
                });
                """)
                sb = {
                    "meta": {"width": 1920, "height": 1080, "fps": 30, "duration": 9.0, "no_presenter": True},
                    "scenes": [
                        {"id": "s01", "renderer": "chart_scene", "start": 0.0, "end": 3.0, "data": {}, "lottie_overlays": [{"src": "missing.json"}]},
                        {"id": "s02", "renderer": "slice_scene", "start": 3.0, "end": 6.0, "data": {}},
                        {"id": "s03", "renderer": "lottie_stage", "start": 6.0, "end": 9.0, "data": {}},
                    ],
                    "_speech": {"scene_cues": {"s01": {"hit": 0.4}}},
                }
                page.evaluate("sb => window.loadStoryboard(sb)", sb)
                page.evaluate("() => window.renderAt(1.0)")
                chart_info = page.evaluate("""() => {
                    const root = document.querySelector('.kb-chart-track-tour');
                    const callout = document.querySelector('[data-koubo-focus-box="1"]');
                    const cs = root ? getComputedStyle(root) : null;
                    const ccs = callout ? getComputedStyle(callout) : null;
                    return {
                      chart_font: cs ? cs.fontFamily : "",
                      callout_font: ccs ? ccs.fontFamily : "",
                      kc_eq: window.KC === window.KouboCanvas,
                      has_math: ['clamp','lerp','invLerp','remap','smoothstep','easeInCubic','easeOutCubic','easeInOutCubic','easeOutQuart','easeOutExpo','easeOutBack','cubicBezier','spring','stagger','stepProgress'].every(k => typeof window.KC[k] === 'function'),
                      root_var: getComputedStyle(document.documentElement).getPropertyValue('--kb-font-sans').trim(),
                      chart_exists: !!root,
                    };
                }""")
                page.evaluate("() => window.renderAt(4.0)")
                slice_info = page.evaluate("""() => {
                    const root = document.querySelector('.kb-ui-slice-relay');
                    const cs = root ? getComputedStyle(root) : null;
                    return { slice_font: cs ? cs.fontFamily : "", slice_exists: !!root };
                }""")
                # 缺 window.KouboLottie 的 lottie_overlays 场景 + 占位数字 b.y0 采集
                page.evaluate("() => window.renderAt(7.0)")
                dom_info = page.evaluate("() => window.__kouboInspectDom()")
                # 缺 id/renderer 时按索引回退 s01
                cue_fallback = page.evaluate("""() => {
                    const sc = { start: 0, end: 3, speech_cues: [] };
                    const sb2 = { meta: { width: 1920, height: 1080 }, scenes: [sc], _speech: { scene_cues: { s01: { hit: 0.4 } }, words: [] } };
                    window.loadStoryboard(sb2);
                    return window.KouboCanvas.getSceneCues(sc).hit;
                }""")
                stage_errors = page.evaluate("() => window.__kouboErrors || []")
            finally:
                browser.close()
        self.assertEqual(errors, [])
        self.assertEqual(stage_errors, [])
        self.assertTrue(chart_info["kc_eq"])
        self.assertTrue(chart_info["has_math"])
        self.assertIn("KouboSans", chart_info["root_var"])
        self.assertTrue(chart_info["chart_exists"])
        self.assertIn("KouboSans", chart_info["chart_font"])
        self.assertNotIn("Microsoft YaHei", chart_info["chart_font"])
        self.assertNotIn("SimSun", chart_info["chart_font"])
        self.assertIn("KouboSans", chart_info["callout_font"])
        self.assertTrue(slice_info["slice_exists"])
        self.assertIn("KouboSans", slice_info["slice_font"])
        self.assertNotIn("Microsoft YaHei", slice_info["slice_font"])
        self.assertNotIn("SimSun", slice_info["slice_font"])
        self.assertTrue(dom_info.get("ok"))
        self.assertTrue(dom_info.get("placeholder_tokens"))
        self.assertIsInstance(dom_info["placeholder_tokens"][0].get("y"), int)
        self.assertAlmostEqual(cue_fallback, 0.4)

    # ── A7 ────────────────────────────────────────────────────────────────
    def test_audio_scans_all_44_custom_sfx_and_17_bgm_aliases(self) -> None:
        assets = audio.ensure_default_audio_assets()
        custom_stems = {p.stem for p in (ROOT / "assets" / "audio" / "custom").glob("*.wav")}
        sfx_stems = {s for s in custom_stems if not s.startswith("bgm_")}
        bgm_stems = {s for s in custom_stems if s.startswith("bgm_")}
        self.assertGreaterEqual(len(sfx_stems), 44)
        self.assertGreaterEqual(len(bgm_stems), 17)
        self.assertEqual(len(sfx_stems), 44)
        self.assertEqual(len(bgm_stems), 17)
        for stem in custom_stems:
            self.assertIn(stem, assets, f"custom 槽位被丢弃: {stem}")
        for stem in ("cartoon_boing", "liquid_water_drop", "pencil_sketch", "retro_8bit_coin", "retro_8bit_jump"):
            self.assertIn(stem, assets)
            self.assertEqual(Path(assets[stem]).parent.resolve(), (ROOT / "assets" / "audio" / "custom").resolve())

        # 全部 44 槽都能进入 build_sfx_events（显式 cue 不被丢弃）
        cue_list = []
        t_cur = 0.6
        for stem in sorted(sfx_stems):
            cue_list.append({"t": round(t_cur, 3), "name": stem, "gain": 0.7, "align": "start"})
            t_cur += 0.5
        sb = {
            "meta": {"duration": t_cur + 1.0, "no_presenter": True},
            "scenes": [],
            "audio": {
                "bgm_enabled": False,
                "sfx_enabled": True,
                "sfx_policy": "legacy",
                "sfx_volume": 0.5,
                "sfx_cues": cue_list,
            },
        }
        events = audio.build_sfx_events(sb, t_cur + 1.0)
        event_names = {ev["name"] for ev in events}
        self.assertTrue(sfx_stems.issubset(event_names), f"被丢弃槽位: {sorted(sfx_stems - event_names)}")
        for stem in ("cartoon_boing", "liquid_water_drop", "pencil_sketch", "retro_8bit_coin", "retro_8bit_jump"):
            self.assertIn(stem, event_names)

        # BGM_STYLE_MAP 全部别名都能正确驱动 _adapt_sfx_to_mood
        for alias, canonical in audio.BGM_STYLE_MAP.items():
            got = audio._adapt_sfx_to_mood("pop_card", alias)
            if canonical in ("bgm_warm_story", "bgm_felt_piano", "bgm_humanist_hope"):
                self.assertIsNone(got, alias)
            elif canonical in ("bgm_cinematic_epic", "bgm_investigative_doc"):
                self.assertEqual(got, "soft_thud", alias)
            elif canonical in (
                "bgm_clean_minimal", "bgm_lofi_editorial", "bgm_silicon_minimal",
                "bgm_science_pulse", "bgm_chill_jazz", "bgm_deep_ambient",
            ):
                self.assertEqual(got, "wood_tap", alias)
            else:
                self.assertEqual(got, "wood_tap", alias)

    def test_autofill_scans_layers_sfx_query_and_unblocks_deadlock(self) -> None:
        with tempfile.TemporaryDirectory(prefix="koubo_layer_sfx_") as td:
            proj = Path(td) / "proj"
            proj.mkdir()
            sb = {
                "meta": {"duration": 4.0, "no_presenter": True},
                "scenes": [],
                "audio": {
                    "sfx_cues": [{
                        "t": 1.0,
                        "layers": [
                            {"sfx_query": "laser whoosh layered impact", "gain": 0.6, "offset_ms": 40},
                            {"name": "whoosh_cut", "gain": 0.4},
                        ],
                    }],
                },
            }
            (proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")

            cand = {
                "key": "mock_laser_layer", "provider": "freesound", "title": "Mock Laser Layer",
                "license": "CC0", "commercial_safe": True, "attribution_required": False, "warnings": [],
            }

            def _fake_fetch(keys, out_dir, **kwargs):
                out_p = Path(out_dir) / "mock_laser_layer.wav"
                _write_sfx_wav(out_p)
                return {
                    "items": [{
                        "ok": True, "file": str(out_p), "key": "mock_laser_layer",
                        "provider": "freesound", "title": "Mock Laser Layer", "author": "tester",
                        "license": "CC0", "attribution_required": False,
                        "inspect": {"duration_sec": 0.22, "energy_sparkline": "▁▂▇▃▁"},
                    }]
                }

            with mock.patch.object(sfx, "search_sfx", return_value={"candidates": [cand]}), \
                    mock.patch.object(sfx, "save_sfx_index", return_value=None), \
                    mock.patch.object(sfx, "fetch_sfx_keys", side_effect=_fake_fetch):
                rep = sfx.autofill_project_sfx(proj, max_clips=4, bind=True, bespoke=False)
            self.assertEqual(rep["tasks_planned"], 1)
            self.assertEqual(rep["resolved_count"], 1)
            self.assertTrue(rep["storyboard_updated"])
            self.assertEqual(rep["items"][0]["kind"], "layer_query")
            self.assertEqual(rep["items"][0]["raw_cue"], "laser whoosh layered impact")
            updated = json.loads((proj / "storyboard.json").read_text(encoding="utf-8"))
            layer0 = updated["audio"]["sfx_cues"][0]["layers"][0]
            self.assertEqual(layer0["path"], "assets/sfx/mock_laser_layer.wav")
            self.assertEqual(layer0["name"], "mock_laser_layer")
            self.assertEqual(sound_pass.find_unresolved_sfx_queries(updated, proj), [])
            events = audio.build_sfx_events(updated, 4.0, project_dir=proj)
            self.assertTrue(any(ev["name"] == "mock_laser_layer" for ev in events))

    # ── A8 ────────────────────────────────────────────────────────────────
    def test_jianying_camera_keys_and_markdown_strip(self) -> None:
        with tempfile.TemporaryDirectory(prefix="koubo_jy_srt_") as td:
            srt = Path(td) / "subs.srt"
            jianying._write_srt(
                [{"start": 0.0, "end": 1.2, "text": "用 **AI** 自动发了 **104** 条视频"}],
                srt,
            )
            srt_text = srt.read_text(encoding="utf-8")
            self.assertIn("用 AI 自动发了 104 条视频", srt_text)
            self.assertNotIn("**", srt_text)
            self.assertEqual(jianying._strip_md_emphasis("保留 **重点词** 纯净文本"), "保留 重点词 纯净文本")

        sb = {
            "camera_track": [{
                "at": 1.0, "zoom": 1.6, "target": [0.3, 0.4],
                "in_ms": 300, "hold_ms": 800, "out_ms": 350,
            }],
            "scenes": [{
                "id": "s1", "start": 2.0, "end": 5.0,
                "focus_zooms": [{
                    "at": 2.4, "zoom": 1.4, "target": [0.7, 0.6],
                    "in_ms": 250, "hold_ms": 600,
                }],
            }],
        }
        cues = normalize_camera_track(sb)
        self.assertEqual(len(cues), 2)
        for cue in cues:
            self.assertIn("at", cue)
            self.assertIn("t_in_end", cue)
            self.assertIn("t_hold_end", cue)
            self.assertIn("t_out_end", cue)
            pts = jianying._camera_cue_keyframes(cue, 6.0)
            self.assertGreaterEqual(len(pts), 3)
            self.assertAlmostEqual(pts[0][1], 1.0)
            self.assertAlmostEqual(pts[1][1], float(cue["zoom"]))
            self.assertAlmostEqual(pts[-1][1], 1.0)
            self.assertAlmostEqual(pts[0][0], float(cue["at"]))
            self.assertAlmostEqual(pts[-1][0], float(cue["t_out_end"]))
            self.assertTrue(any(abs(p[2]) > 1e-6 or abs(p[3]) > 1e-6 for p in pts))
        # 旧键名安全回退
        legacy_pts = jianying._camera_cue_keyframes(
            {"start": 0.5, "end": 2.0, "focus": [0.65, 0.42], "zoom": 1.35},
            6.0,
        )
        self.assertEqual(len(legacy_pts), 4)
        self.assertAlmostEqual(legacy_pts[0][0], 0.5)
        self.assertAlmostEqual(legacy_pts[-1][0], 2.0)
        self.assertAlmostEqual(legacy_pts[1][1], 1.35)

    # ── B1 ────────────────────────────────────────────────────────────────
    def test_payoff_probe_points_generalize_across_finance_history_medical(self) -> None:
        pattern = _PAYOFF_TOKEN_RE.pattern
        for banned in (
            "DeepSeek", "Kimi", "GLM", "MiniMax", "Opus", "GPT", "WorkBuddy",
            "全场第一", "高倍率", "地板档", "消耗列表",
        ):
            self.assertNotIn(banned, pattern)
        self.assertNotIn("隐私计划", qa._ASR_TYPO_BLACKLIST)
        self.assertNotIn("workbudd", STAGE_HTML_PATH.read_text(encoding="utf-8").lower())

        self.assertIsNotNone(_PAYOFF_TOKEN_RE.search("1929 年道琼斯指数暴跌 89%"))
        self.assertIsNotNone(_PAYOFF_TOKEN_RE.search("三年翻了三倍"))
        self.assertIsNotNone(_PAYOFF_TOKEN_RE.search("相比去年成本下降了 15%"))
        self.assertTrue(_looks_like_payoff_contrast("顶档跑一次够它跑快十五回"))

        with tempfile.TemporaryDirectory(prefix="koubo_payoff_general_") as td:
            proj = Path(td) / "proj"
            proj.mkdir()
            subs = [
                {"start": 0.0, "end": 3.0, "text": "1929 年道琼斯指数暴跌 89%，相比之下黄金只跌了 12%"},
                {"start": 3.0, "end": 6.0, "text": "这场大流行持续了 4 年，带走了 3000 万人口"},
                {"start": 6.0, "end": 9.0, "text": "青霉素把感染死亡率从 15% 降到 3%，康复时间缩短了 5 天"},
                {"start": 9.0, "end": 12.0, "text": "十年期国债收益率只有 2.5%，通胀却高达 4%"},
            ]
            (proj / "subtitles.json").write_text(json.dumps(subs, ensure_ascii=False), encoding="utf-8")
            sb = {
                "meta": {"duration": 16.0},
                "payoff_manifest": [
                    {"at_sec": 14.0, "label": "显式声明证据", "spoken": "科研团队公布三期临床结果", "expected_tokens": ["98%"]},
                ],
            }
            pts = _build_payoff_probe_points(proj, sb, 16.0)
            self.assertGreaterEqual(len(pts), 5)
            spoken_blob = " | ".join(p["spoken"] for p in pts)
            self.assertIn("道琼斯", spoken_blob)
            self.assertIn("大流行", spoken_blob)
            self.assertIn("青霉素", spoken_blob)
            self.assertIn("国债", spoken_blob)
            self.assertTrue(any(p["source"] == "manifest" and p["label"] == "显式声明证据" for p in pts))
            # 财经/医疗对比句应触发下半屏空黑检查
            self.assertTrue(any(p["check_void"] for p in pts))


if __name__ == "__main__":
    unittest.main()
