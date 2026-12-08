"""Visual Library, Style Remix, Creator Profile, Motion Boost, Clay Atlas & VibeKit Camera/Lighting Tests."""

from __future__ import annotations

import json
import subprocess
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

from koubo.atlas import generate_visual_atlas
from koubo.config import ASSETS_VISUAL_LIBRARY_DIR
from koubo.primitives import rank_primitives_for_slot
from koubo.qa import run_qa_audit
from koubo.scaffold import generate_storyboard_scaffold
from koubo.themes import (
    contrast_ratio,
    get_theme,
    list_themes,
    resolve_stage_theme_binding,
)
from koubo.visual_library import (
    apply_profile_to_meta,
    delete_custom_style,
    ensure_wcag_palette,
    load_creator_profile,
    load_custom_style,
    load_film_history_styles,
    load_motion_prompt_catalog,
    remix_themes,
    save_creator_profile,
    save_custom_style,
    save_style_from_reference,
    search_film_history_styles,
    search_motion_prompts,
)


class VisualLibraryAndAtlasTests(unittest.TestCase):
    def test_motion_prompt_264_catalog_and_license(self) -> None:
        lic = ASSETS_VISUAL_LIBRARY_DIR / "MOTION_PROMPT_LICENSE.txt"
        self.assertTrue(lic.is_file(), "Missing MIT license attribution for showheyohtaki/motion-prompt")
        self.assertIn("MIT License", lic.read_text(encoding="utf-8"))

        cat = load_motion_prompt_catalog()
        self.assertEqual(cat["count"], 264)
        self.assertEqual(len(cat["packs"]), 11)
        self.assertEqual(len(cat["items"]), 264)

        hit_dz = search_motion_prompts("#032")
        self.assertEqual(len(hit_dz), 1)
        self.assertEqual(hit_dz[0]["name_zh"], "滑动变焦")
        self.assertIn("applyCameraMove", hit_dz[0]["engine_bridge"]["api"])

        bridged = search_motion_prompts("", bridged_only=True, limit=100)
        self.assertGreaterEqual(len(bridged), 30)

    def test_film_history_48_styles_catalog(self) -> None:
        fh = load_film_history_styles()
        self.assertGreaterEqual(len(fh["eras"]), 8)
        self.assertGreaterEqual(len(fh["styles"]), 48)

        hits = search_film_history_styles("王家卫")
        self.assertEqual(len(hits), 1)
        self.assertIn("Wong Kar-wai", hits[0]["name_en"])
        self.assertTrue(hits[0]["prompt_zh"])
        self.assertTrue(hits[0]["prompt_en"])

    def test_remix_wcag_guard_and_custom_style_roundtrip(self) -> None:
        remixed = remix_themes(
            ["saas_violet", "archival_paper", "midnight_blueprint", "editorial_mono"],
            count=8,
            seed="unit_test",
        )
        self.assertEqual(len(remixed), 8)
        for rm in remixed:
            cr_l = contrast_ratio(rm["light"]["accent"], rm["light"]["bg"])
            cr_d = contrast_ratio(rm["dark"]["accent"], rm["dark"]["bg"])
            self.assertGreaterEqual(cr_l, 4.5, f"{rm['id']} light accent CR={cr_l}")
            self.assertGreaterEqual(cr_d, 4.5, f"{rm['id']} dark accent CR={cr_d}")
            self.assertIn("lineage", rm)

        # Ensure bad low-contrast custom palette gets automatically healed
        bad = {
            "id": "bad_pastel",
            "base_aesthetic": "saas_violet",
            "light": {"bg": "#FFFFFF", "accent": "#EFEFEF", "ink": "#CCCCCC"},
            "dark": {"bg": "#141418", "accent": "#1E1E24", "ink": "#222228"},
        }
        healed = ensure_wcag_palette(bad)
        self.assertGreaterEqual(contrast_ratio(healed["light"]["accent"], healed["light"]["bg"]), 4.5)
        self.assertGreaterEqual(contrast_ratio(healed["dark"]["accent"], healed["dark"]["bg"]), 4.5)
        self.assertGreaterEqual(contrast_ratio(healed["light"]["ink"], healed["light"]["bg"]), 7.0)

        # Round-trip save & delete inside temp dir (keeps repo clean)
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            saved = save_custom_style(remixed[0], style_id="unit_mix_style", styles_dir=td_path)
            loaded = load_custom_style("unit_mix_style", styles_dir=td_path)
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["light"]["accent"], saved["light"]["accent"])
            self.assertTrue(delete_custom_style("unit_mix_style", styles_dir=td_path))
            self.assertIsNone(load_custom_style("unit_mix_style", styles_dir=td_path))

        # Built-in 10 themes contract must remain intact
        self.assertEqual(len(list_themes()), 10)

    def test_save_style_from_reference_image(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            img = np.full((360, 640, 3), (26, 22, 18), dtype=np.uint8)
            cv2.rectangle(img, (180, 90), (460, 270), (235, 165, 42), -1)  # BGR warm blue-amber accent
            ref_jpg = td_path / "viral_ref.jpg"
            cv2.imwrite(str(ref_jpg), img)

            saved = save_style_from_reference(
                ref_jpg,
                style_id="ref_unit_style",
                label="单测收藏爆款风",
                styles_dir=td_path / "styles",
            )
            self.assertEqual(saved["id"], "ref_unit_style")
            self.assertEqual(saved["origin"], "reference_capture")
            self.assertGreaterEqual(saved["wcag"]["light_accent"], 4.5)
            self.assertGreaterEqual(saved["wcag"]["dark_accent"], 4.5)
            self.assertTrue(Path(saved["file_path"]).is_file())

    def test_creator_profile_and_motion_boost_in_primitives_and_scaffold(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            prof = save_creator_profile(
                {
                    "id": "yousir_test",
                    "name": "游sir测试主号",
                    "brand": "游SIR 实验室",
                    "base_aesthetic": "archival_paper",
                    "accent_light": "#B63319",
                    "accent_dark": "#EAB308",
                    "editing_style": "xiaolin",
                    "motion_boost": "engaging",
                    "subtitle_style": "minimal_low",
                    "signature_moves": ["#001", "#032"],
                },
                profiles_dir=td_path / "profiles",
            )
            loaded = load_creator_profile("yousir_test", profiles_dir=td_path / "profiles")
            self.assertEqual(loaded["brand"], "游SIR 实验室")

            meta_merged = apply_profile_to_meta({}, loaded)
            self.assertEqual(meta_merged["brand"], "游SIR 实验室")
            self.assertEqual(meta_merged["aesthetic"], "archival_paper")
            self.assertEqual(meta_merged["motion_boost"], "engaging")
            self.assertEqual(meta_merged["creator_profile"]["signature_moves"], ["#001", "#032"])

            # Verify motion_boost increases score of mid/high energy primitives
            r_std = rank_primitives_for_slot("揭秘一个反常识真相，3倍效率提升", slot_idx=0, total_slots=8, motion_boost="standard", top_k=10)
            r_eng = rank_primitives_for_slot("揭秘一个反常识真相，3倍效率提升", slot_idx=0, total_slots=8, motion_boost="engaging", top_k=10)
            eng_mid_high = sum(1 for c in r_eng["candidates"][:5] if c["energy"] in ("mid", "high"))
            self.assertGreaterEqual(eng_mid_high, 2)
            self.assertIsNotNone(r_std["selected"])

            # Verify scaffold generates framed_media_callout with engaging annotations & QA accepts engaging boost
            proj = td_path / "demo_proj"
            (proj / "assets" / "own").mkdir(parents=True)
            img = np.full((1080, 1920, 3), (40, 48, 60), dtype=np.uint8)
            cv2.imwrite(str(proj / "assets" / "own" / "demo_ui.jpg"), img)
            subs = [
                {"start": 0.0, "end": 4.0, "text": "告诉你一个扎心的事实，决定片子质感的是视觉素材库。"},
                {"start": 4.0, "end": 8.0, "text": "第一步建立自己的视觉风格图鉴，对比实测效率提升三倍。"},
                {"start": 8.0, "end": 12.0, "text": "第二步把动效白模化，动作骨架与皮肤彻底剥离。"},
                {"start": 12.0, "end": 16.0, "text": "第三步把风格两两混搭并叠加个人指纹，关注下期继续拆解。"},
            ]
            (proj / "subtitles.json").write_text(json.dumps(subs, ensure_ascii=False), encoding="utf-8")

            sc_res = generate_storyboard_scaffold(
                proj,
                aesthetic="archival_paper",
                motion_boost="engaging",
                no_presenter=True,
                overwrite=True,
                record_usage=False,
            )
            self.assertEqual(sc_res["motion_boost"], "engaging")
            sb = json.loads((proj / "storyboard.json").read_text(encoding="utf-8"))
            self.assertEqual(sb["meta"]["motion_boost"], "engaging")
            callout_scenes = [s for s in sb["scenes"] if s.get("template") == "framed_media_callout"]
            self.assertTrue(callout_scenes, "Expected at least one framed_media_callout scene")
            self.assertTrue(callout_scenes[0]["data"].get("annotations"), "Engaging mode should add callout annotations")

            qa_res = run_qa_audit(proj, mode="plan", strict=False)
            self.assertEqual(qa_res["metrics"]["motion_boost"], "engaging")

    def test_stage_binding_for_custom_theme(self) -> None:
        base_aes, ov = resolve_stage_theme_binding("saas_violet")
        self.assertEqual(base_aes, "saas_violet")
        self.assertEqual(ov, {})
        th = get_theme("editorial_mono")
        self.assertEqual(th["id"], "editorial_mono")

    def test_atlas_generation_and_chrome_interactive_smoke(self) -> None:
        from playwright.sync_api import sync_playwright

        out_html = ROOT / "output" / "visual_atlas.html"
        res = generate_visual_atlas(out_path=out_html, open_browser=False)
        self.assertTrue(out_html.is_file())
        self.assertEqual(res["primitives_count"], 64)
        self.assertEqual(res["motion_prompt_count"], 264)
        self.assertGreaterEqual(res["film_history_count"], 48)

        page_errors: list[str] = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                channel="chrome",
                headless=True,
                args=["--disable-gpu-sandbox", "--allow-file-access-from-files"],
            )
            try:
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                page.on("pageerror", lambda err: page_errors.append(str(err)))
                page.goto(out_html.resolve().as_uri(), wait_until="load")

                # Tab 1: Styles + Remix Lab
                self.assertGreaterEqual(page.locator("#styles-grid .card").count(), 10)
                self.assertEqual(page.locator("#remix-grid .card").count(), 9)

                # Tab 2: Clay Motion Gallery & Live Stage Iframe + Skin Switch
                page.click('#nav-tabs [data-tab="clay"]')
                self.assertEqual(page.locator("#clay-grid .card").count(), 64)
                page.wait_for_timeout(600)
                # Switch skin from clay_light to midnight_blueprint
                page.click('#clay-skin-bar [data-skin="midnight_blueprint"]')
                page.wait_for_timeout(200)
                self.assertIn("active", page.get_attribute('#clay-skin-bar [data-skin="midnight_blueprint"]', "class") or "")

                # Tab 3: Motion Prompt 264 + Bridged Filter
                page.click('#nav-tabs [data-tab="motion"]')
                self.assertEqual(page.locator("#mp-grid .card").count(), 264)
                page.click("#btn-mp-bridged")
                bridged_cnt = page.locator("#mp-grid .card").count()
                self.assertGreaterEqual(bridged_cnt, 30)
                self.assertLess(bridged_cnt, 264)

                # Tab 4: Film History & Profiles
                page.click('#nav-tabs [data-tab="history"]')
                self.assertGreaterEqual(page.locator("#fh-grid .card").count(), 48)

                # Also verify VibeKit camera/lighting & KouboMotion physics directly in browser
                vibe_stage = ROOT / "vibe" / "stage.html"
                page2 = browser.new_page(viewport={"width": 1280, "height": 720})
                page2.on("pageerror", lambda err: page_errors.append(str(err)))
                page2.goto(vibe_stage.resolve().as_uri(), wait_until="load")
                vibe_check = page2.evaluate(
                    """() => {
                        const cv = document.createElement('canvas');
                        const studio = VibeKit.createStudio3D(cv, { width: 320, height: 180 });
                        const cam1 = VibeKit.applyCameraMove(studio.camera, 'dolly_zoom', 0.65);
                        const cam2 = VibeKit.applyCameraMove(studio.camera, 'orbit', 0.5);
                        const cam3 = VibeKit.applyCameraMove(studio.camera, 'dutch_angle', 1.0);
                        const light1 = VibeKit.applyLightingPreset(studio, 'rembrandt');
                        const light2 = VibeKit.applyLightingPreset(studio, 'rim_neon');
                        const th = VibeKit.applyTheme('archival_paper', 'dark', { dark: { accent: '#F59E0B' } });
                        return {
                            movesCount: VibeKit.CAMERA_MOVES.length,
                            lightsCount: Object.keys(VibeKit.LIGHTING_PRESETS).length,
                            cam1Ok: cam1.applied && cam1.fov > 40,
                            cam2Ok: cam2.applied,
                            cam3Roll: cam3.rollDeg,
                            light1Ok: light1.applied && light1.preset === 'rembrandt',
                            light2Ok: light2.applied && light2.preset === 'rim_neon',
                            customAccent: th.accent,
                        };
                    }"""
                )
                self.assertGreaterEqual(vibe_check["movesCount"], 14)
                self.assertGreaterEqual(vibe_check["lightsCount"], 9)
                self.assertTrue(vibe_check["cam1Ok"])
                self.assertTrue(vibe_check["cam2Ok"])
                self.assertGreater(abs(vibe_check["cam3Roll"]), 5.0)
                self.assertTrue(vibe_check["light1Ok"])
                self.assertTrue(vibe_check["light2Ok"])
                self.assertEqual(vibe_check["customAccent"], "#F59E0B")

                # Verify stage.html clay_mode & KouboMotion physics
                stage_html = ROOT / "templates" / "stage.html"
                page3 = browser.new_page(viewport={"width": 1280, "height": 720})
                page3.on("pageerror", lambda err: page_errors.append(str(err)))
                page3.goto(stage_html.resolve().as_uri(), wait_until="load")
                stage_check = page3.evaluate(
                    """() => {
                        window.loadStoryboard({
                            meta: { width: 1920, height: 1080, aesthetic: 'saas_violet', clay_mode: 'light' },
                            scenes: [{ start: 0, end: 4, theme: 'light', template: 'kinetic_stamp_pop', data: { text: '白模测试', start_at: 0.1 } }]
                        });
                        window.renderAt(1.0);
                        const isClay = document.documentElement.classList.contains('koubo-clay-mode');
                        const ant = window.KouboMotion.anticipation(0.12);
                        const sq = window.KouboMotion.squashStretch(0.25);
                        return { isClay, ant, sqOk: sq.sx > 1 && sq.sy < 1 };
                    }"""
                )
                self.assertTrue(stage_check["isClay"])
                self.assertLess(stage_check["ant"], 0.0)
                self.assertTrue(stage_check["sqOk"])
            finally:
                browser.close()

        self.assertEqual(page_errors, [], f"Unexpected browser JS errors: {page_errors}")

    def test_cli_style_and_profile_commands(self) -> None:
        p1 = subprocess.run(
            [sys.executable, str(ROOT / "make_video.py"), "style", "motion-prompt", "--query", "#032"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(p1.returncode, 0, p1.stderr)
        self.assertIn("滑动变焦", p1.stdout)

        p2 = subprocess.run(
            [sys.executable, str(ROOT / "make_video.py"), "style", "remix", "--from", "saas_violet,archival_paper,midnight_blueprint", "--count", "4"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(p2.returncode, 0, p2.stderr)
        self.assertIn("混搭", p2.stdout)

        p3 = subprocess.run(
            [sys.executable, str(ROOT / "make_video.py"), "profile", "list"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(p3.returncode, 0, p3.stderr)
        self.assertIn("default_engaging", p3.stdout)


if __name__ == "__main__":
    unittest.main()
