"""Freshness anti-reuse (b-roll & primitives), 48 film-history theme compilation,
264 Motion Prompt production wiring, smart lookdev & active creator profile tests.
"""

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

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from koubo.config import STAGE_HTML_PATH
from koubo.graphics import _inject_stage_plugins, resolve_stage_plugins
from koubo.lookdev import build_smart_lookdev_options, generate_style_previews
from koubo.primitives import (
    backfill_primitive_usage_ledger,
    load_primitive_usage_history,
    rank_primitives_for_slot,
    record_project_primitives,
)
from koubo.qa import run_qa_audit
from koubo.scaffold import generate_storyboard_scaffold
from koubo.stock import (
    _fetch_local_library,
    available_providers,
    backfill_broll_usage_ledger,
    load_broll_usage_history,
    record_project_broll_usage,
)
from koubo.themes import (
    contrast_ratio,
    get_theme,
    list_all_themes,
    list_themes,
    resolve_stage_theme_binding,
)
from koubo.visual_library import (
    compile_film_history_style,
    get_active_creator_profile_id,
    list_creator_profiles,
    list_film_history_style_ids,
    load_active_creator_profile,
    recommend_film_history_styles,
    remix_themes,
    save_creator_profile,
    select_motion_prompts_for_scene,
    set_active_creator_profile,
)


class FreshnessAndVisualPipelineTests(unittest.TestCase):
    def test_all_48_film_history_styles_compile_wcag_and_bind_stage(self) -> None:
        fh_ids = list_film_history_style_ids()
        self.assertGreaterEqual(len(fh_ids), 48)
        self.assertEqual(len(list_themes()), 10)
        all_with_fh = list_all_themes(include_custom=True, include_film_history=True)
        self.assertGreaterEqual(len(all_with_fh), 58)

        for fid in fh_ids:
            th = get_theme(fid)
            self.assertEqual(th["id"], fid)
            self.assertEqual(th.get("origin"), "film_history")
            cr_l = contrast_ratio(th["light"]["accent"], th["light"]["bg"])
            cr_d = contrast_ratio(th["dark"]["accent"], th["dark"]["bg"])
            ink_l = contrast_ratio(th["light"]["ink"], th["light"]["bg"])
            ink_d = contrast_ratio(th["dark"]["ink"], th["dark"]["bg"])
            self.assertGreaterEqual(cr_l, 4.5, f"{fid} light accent CR={cr_l}")
            self.assertGreaterEqual(cr_d, 4.5, f"{fid} dark accent CR={cr_d}")
            self.assertGreaterEqual(ink_l, 6.5, f"{fid} light ink CR={ink_l}")
            self.assertGreaterEqual(ink_d, 6.5, f"{fid} dark ink CR={ink_d}")

            base_aes, ov = resolve_stage_theme_binding(fid)
            self.assertIn(base_aes, list_themes())
            self.assertIn("light", ov)
            self.assertIn("dark", ov)

        # Verify remix_themes directly accepts film-history IDs as parents
        remixed = remix_themes(["saas_violet", "fh_19_wong_kar_wai", "fh_08_bauhaus"], count=4, seed="fh_mix")
        self.assertEqual(len(remixed), 4)
        lineage_parents = {
            p
            for r in remixed
            for p in (r["lineage"]["canvas_from"], r["lineage"]["accent_from"])
        }
        self.assertTrue(any(p.startswith("fh_") for p in lineage_parents))

    def test_film_history_themes_render_distinct_visuals_in_chrome_stage(self) -> None:
        from playwright.sync_api import sync_playwright

        test_themes = ["saas_violet", "fh_02_cyanotype", "fh_19_wong_kar_wai", "fh_36_kinetic_brutalist_paper"]
        css_paths, js_paths = resolve_stage_plugins(ROOT, {})
        css_texts = [p.read_text(encoding="utf-8") for p in css_paths]
        js_texts = [p.read_text(encoding="utf-8") for p in js_paths]
        means: dict[str, np.ndarray] = {}
        page_errors: list[str] = []

        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                channel="chrome",
                headless=True,
                args=["--disable-gpu-sandbox", "--allow-file-access-from-files"],
            )
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
                page.on("pageerror", lambda err: page_errors.append(str(err)))
                page.goto(STAGE_HTML_PATH.resolve().as_uri(), wait_until="load")
                page.evaluate("() => document.fonts.ready")
                _inject_stage_plugins(page, css_texts, js_texts)

                for tid in test_themes:
                    base_aes, ov = resolve_stage_theme_binding(tid)
                    sb = {
                        "meta": {
                            "aspect": "16:9",
                            "width": 1280,
                            "height": 720,
                            "aesthetic": base_aes,
                            "theme_overrides": ov,
                            "brand": "TEST",
                        },
                        "chapters": [{"name": "01 开场", "start": 0.0}],
                        "scenes": [
                            {
                                "start": 0.0,
                                "end": 4.0,
                                "theme": "dark",
                                "template": "stamp_verdict_seal",
                                "data": {
                                    "eyebrow": "视觉风格编译测试",
                                    "title": f"主题实测 · {tid}",
                                    "verdict": "实时编译双极性主题生效",
                                    "seal": "通过",
                                    "stamp_at": 1.0,
                                },
                            }
                        ],
                    }
                    page.evaluate("sb => window.loadStoryboard(sb)", sb)
                    page.evaluate("t => window.renderAt(t)", 2.2)
                    png_bytes = page.screenshot(type="png")
                    img = cv2.imdecode(np.frombuffer(png_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
                    self.assertIsNotNone(img)
                    means[tid] = img.mean(axis=(0, 1))
            finally:
                browser.close()

        self.assertEqual(page_errors, [], f"Stage JS errors: {page_errors}")
        # Verify film-history styles produce genuinely distinct rendered color signatures vs saas_violet
        diff_cnt = 0
        for tid in test_themes[1:]:
            dist = float(np.linalg.norm(means[tid] - means["saas_violet"]))
            if dist > 4.0:
                diff_cnt += 1
        self.assertGreaterEqual(diff_cnt, 2, f"Expected distinct visual renders, got means={means}")

    def test_stock_prefer_fresh_order_and_broll_cooldown_ledger(self) -> None:
        provs_fresh_img = available_providers("image", prefer_fresh=True)
        provs_local_img = available_providers("image", prefer_fresh=False)
        if "local" in provs_fresh_img:
            self.assertEqual(provs_fresh_img[-1], "local")
            self.assertIn("local_fresh", provs_fresh_img)
        if "local" in provs_local_img:
            self.assertEqual(provs_local_img[0], "local")

        provs_fresh_vid = available_providers("video", prefer_fresh=True)
        if "local" in provs_fresh_vid:
            self.assertEqual(provs_fresh_vid[-1], "local")
            self.assertIn("local_fresh", provs_fresh_vid)

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            f_old = td_path / "lib" / "a_laptop_old.jpg"
            f_new = td_path / "lib" / "b_laptop_fresh.jpg"
            f_old.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(f_old), np.full((720, 1280, 3), (30, 40, 50), dtype=np.uint8))
            cv2.imwrite(str(f_new), np.full((720, 1280, 3), (60, 80, 110), dtype=np.uint8))

            ledger_fp = td_path / "broll_ledger.json"
            record_project_broll_usage("prev_video_1", [f_old], ledger_path=ledger_fp)
            hist = load_broll_usage_history(ledger_path=ledger_fp, exclude_project="curr_video")
            self.assertEqual(len(hist), 1)

            fake_candidates = [
                {
                    "path": f_old,
                    "rel": "images/a_laptop_old.jpg",
                    "kind": "image",
                    "tags": ["laptop", "desk"],
                    "description": "laptop desk",
                    "license": "local-owned",
                    "creator": "local",
                    "searchable": "a_laptop_old laptop desk",
                },
                {
                    "path": f_new,
                    "rel": "images/b_laptop_fresh.jpg",
                    "kind": "image",
                    "tags": ["laptop", "desk"],
                    "description": "laptop desk",
                    "license": "local-owned",
                    "creator": "local",
                    "searchable": "b_laptop_fresh laptop desk",
                },
            ]
            out_dir = td_path / "out_stock"
            out_dir.mkdir()
            with mock.patch("koubo.stock.list_local_library_assets", return_value=fake_candidates):
                picked_fresh_only = _fetch_local_library(
                    "laptop desk",
                    "image",
                    count=2,
                    out_dir=out_dir,
                    exclude_project="curr_video",
                    ledger_path=ledger_fp,
                    fresh_only=True,
                )
                self.assertEqual(len(picked_fresh_only), 1)
                self.assertIn("b_laptop_fresh.jpg", picked_fresh_only[0]["file"])

                picked = _fetch_local_library(
                    "laptop desk",
                    "image",
                    count=2,
                    out_dir=out_dir,
                    exclude_project="curr_video",
                    ledger_path=ledger_fp,
                )
            self.assertEqual(len(picked), 2)
            # Fresh asset must be ranked #1 ahead of recently used asset
            self.assertIn("b_laptop_fresh.jpg", picked[0]["file"])
            self.assertEqual(picked[0]["recent_usage_weight"], 0.0)
            self.assertIn("a_laptop_old.jpg", picked[1]["file"])
            self.assertGreater(picked[1]["recent_usage_weight"], 0.0)

            # Backfill from fake projects directory
            fake_proj = td_path / "projects" / "hist_proj"
            (fake_proj / "assets").mkdir(parents=True)
            media_p = fake_proj / "assets" / "clip.jpg"
            cv2.imwrite(str(media_p), np.full((720, 1280, 3), (90, 90, 90), dtype=np.uint8))
            (fake_proj / "storyboard.json").write_text(
                json.dumps({"media_clips": [{"src": "assets/clip.jpg"}]}),
                encoding="utf-8",
            )
            bf_ledger = td_path / "bf_broll.json"
            bf_res = backfill_broll_usage_ledger(td_path / "projects", ledger_path=bf_ledger)
            self.assertEqual(bf_res["recorded"], 1)
            self.assertTrue(load_broll_usage_history(ledger_path=bf_ledger))

    def test_primitive_backfill_and_freshness_boost(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            proj_a = td_path / "projects" / "old_a"
            proj_a.mkdir(parents=True)
            (proj_a / "storyboard.json").write_text(
                json.dumps(
                    {
                        "meta": {"aesthetic": "saas_violet", "aspect": "16:9"},
                        "scenes": [
                            {"template": "pipeline"},
                            {"template": "saas_curve_flow"},
                            {"template": "framed_media_callout"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            ledger_fp = td_path / "prim_ledger.json"
            bf = backfill_primitive_usage_ledger(td_path / "projects", ledger_path=ledger_fp)
            self.assertEqual(bf["recorded"], 1)

            hist = load_primitive_usage_history(ledger_path=ledger_fp, exclude_project="new_proj")
            self.assertIn("pipeline", hist)
            self.assertNotIn("framed_media_callout", hist)

            text = "第一给边界，第二给靶子，第三定步骤，三步流程拆解"
            r_no_hist = rank_primitives_for_slot(text, cross_project_usage={}, seed_key="s1", top_k=5)
            # Mark top 2 from cold start as recently used
            used_top = [c["id"] for c in r_no_hist["candidates"][:2]]
            record_project_primitives("old_b", used_top, ledger_path=ledger_fp)
            hist2 = load_primitive_usage_history(ledger_path=ledger_fp, exclude_project="new_proj")
            r_with_hist = rank_primitives_for_slot(text, cross_project_usage=hist2, seed_key="s1", top_k=5)
            self.assertNotIn(r_with_hist["selected"]["id"], used_top)
            self.assertIn("跨片新鲜优先", r_with_hist["selected"]["why"])

    def test_motion_prompt_wiring_film_history_scaffold_and_active_profile(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            pdir = td_path / "profiles"
            save_creator_profile(
                {
                    "id": "demo_active",
                    "name": "测试激活主号",
                    "brand": "测试品牌",
                    "base_aesthetic": "saas_violet",
                    "editing_style": "xiaolin",
                    "motion_boost": "engaging",
                    "signature_moves": ["#001", "#021", "#080"],
                },
                profiles_dir=pdir,
            )
            set_active_creator_profile("demo_active", profiles_dir=pdir)
            self.assertEqual(get_active_creator_profile_id(profiles_dir=pdir), "demo_active")
            self.assertNotIn("_active", list_creator_profiles(profiles_dir=pdir))
            active_prof = load_active_creator_profile(profiles_dir=pdir)
            self.assertIsNotNone(active_prof)

            # Smart lookdev mixes anchor + film_history + remix
            smart_opts = build_smart_lookdev_options(
                "AI 提示词方法论：给边界、给靶子、定步骤",
                "unit_smart_proj",
                profile=active_prof,
                count=4,
            )
            self.assertEqual(len(smart_opts), 4)
            keys = [o["key"] for o in smart_opts]
            self.assertEqual(keys[0], "saas_violet")
            self.assertTrue(any(k.startswith("fh_") for k in keys), f"Expected film_history option in {keys}")
            self.assertTrue(any(k.startswith("mix_") for k in keys), f"Expected remix option in {keys}")

            # Motion prompt selection per scene
            mp = select_motion_prompts_for_scene("highlighter_doc_extract", "给一篇好范文划重点", signature_moves=["#080"])
            self.assertTrue(any(x["id"] == "#080" for x in mp["motion_prompts"]))

            # Scaffold directly with a 48 film-history style ID + verify motion_prompts & visual_library_used
            proj = td_path / "fh_proj"
            (proj / "assets" / "own").mkdir(parents=True)
            cv2.imwrite(str(proj / "assets" / "own" / "demo_shot.jpg"), np.full((1080, 1920, 3), (35, 42, 55), dtype=np.uint8))
            subs = [
                {"start": 0.0, "end": 4.2, "text": "你是不是还在对AI说你是专家？这种问法早就过时了。"},
                {"start": 4.2, "end": 8.5, "text": "第一给边界，说清给谁看、在哪发、别踩什么坑。"},
                {"start": 8.5, "end": 12.8, "text": "第二给靶子，直接丢一篇好范文让它照着质感学。"},
                {"start": 12.8, "end": 17.0, "text": "第三定步骤，先出大纲找漏洞，过关了再写正文。"},
            ]
            (proj / "subtitles.json").write_text(json.dumps(subs, ensure_ascii=False), encoding="utf-8")

            sc_res = generate_storyboard_scaffold(
                proj,
                aesthetic="fh_36_kinetic_brutalist_paper",
                motion_boost="engaging",
                no_presenter=True,
                overwrite=True,
                record_usage=False,
                profile="none",
            )
            self.assertEqual(sc_res["style_origin"], "film_history")
            self.assertTrue(sc_res["motion_prompts_used"])

            sb = json.loads((proj / "storyboard.json").read_text(encoding="utf-8"))
            vlu = sb["meta"].get("visual_library_used") or {}
            self.assertEqual(vlu.get("style_origin"), "film_history")
            self.assertEqual(vlu.get("film_history_id"), "fh_36_kinetic_brutalist_paper")
            self.assertTrue(vlu.get("film_history_prompt_zh"))
            self.assertTrue(vlu.get("motion_prompt_ids"))
            self.assertTrue(all(isinstance(s.get("motion_prompts"), list) and len(s["motion_prompts"]) >= 1 for s in sb["scenes"]))

            qa_res = run_qa_audit(proj, mode="plan", strict=False)
            self.assertEqual(qa_res["metrics"]["motion_boost"], "engaging")

            # Verify clearing active profile works cleanly
            set_active_creator_profile("none", profiles_dir=pdir)
            self.assertIsNone(get_active_creator_profile_id(profiles_dir=pdir))

    def test_cli_compile_and_smart_lookdev_smoke(self) -> None:
        cp = subprocess.run(
            [sys.executable, str(ROOT / "make_video.py"), "style", "compile", "fh_19_wong_kar_wai"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(cp.returncode, 0, cp.stderr)
        self.assertIn("fh_19_wong_kar_wai", cp.stdout)
        self.assertIn("CR ", cp.stdout)

        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "smart_ld_proj"
            res = generate_style_previews(
                proj,
                aspect="16:9",
                text_override="AI 不缺专家人设，缺的是清晰上下文。把标签换成标准，效果立竿见影！",
                smart_mix=True,
                profile="none",
            )
            self.assertTrue(Path(res["style_preview_jpg"]).is_file())
            opt_keys = [o["key"] for o in res["options"]]
            self.assertTrue(any(k.startswith("fh_") for k in opt_keys))
            self.assertTrue(any(k.startswith("mix_") for k in opt_keys))


if __name__ == "__main__":
    unittest.main()
